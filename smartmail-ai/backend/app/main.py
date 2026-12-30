"""FastAPI application entrypoint for SmartMail AI."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, Response, status
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException
from pymongo.errors import PyMongoError

from app.api.router import api_router
from app.api.routes.health import check_health, check_readiness
from app.core.config import get_settings
from app.core.database import (
    close_mongo_connection,
    connect_to_mongo,
    format_pymongo_error,
)
from app.core.logging import configure_logging, logger
from app.middleware.request_logging import RequestLoggingMiddleware
from app.schemas.campaign import CampaignError
from app.schemas.email_sending import EmailSendingError
from app.schemas.rag import RagError
from app.services.bulk_sending_worker import campaign_worker_runner

FRONTEND_DIST_DIR = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Manage startup and shutdown lifecycle hooks."""
    configure_logging()
    settings = get_settings()
    logger.info("Starting %s (%s mode).", settings.app_name, settings.app_env)
    if settings.is_cloudinary_configured:
        logger.info(
            "Cloudinary storage configured for cloud '%s'.",
            settings.cloudinary_cloud_name,
        )
    else:
        logger.warning(
            "Cloudinary API secret is not configured; document uploads/downloads require CLOUDINARY_API_SECRET."
        )
    if settings.is_production:
        if settings.mongodb_url.startswith(("mongodb://localhost", "mongodb://127.0.0.1")):
            logger.warning(
                "MONGODB_URL points to localhost in production; configure a MongoDB Atlas URI."
            )
        if not settings.email_credential_encryption_key:
            logger.warning(
                "EMAIL_CREDENTIAL_ENCRYPTION_KEY is not configured; connecting Gmail/Outlook/SMTP accounts will fail."
            )
        if not settings.is_gemini_configured:
            logger.warning(
                "GOOGLE_API_KEY is not configured; Gemini AI generation and RAG embeddings will be unavailable."
            )
        if not settings.smtp_host:
            logger.warning(
                "SMTP_HOST is not configured; production password reset emails will fail until SMTP settings are provided."
            )
    connect_to_mongo()
    if settings.campaign_worker_enabled:
        await campaign_worker_runner.start()
    yield
    await campaign_worker_runner.stop()
    close_mongo_connection()
    logger.info("Stopped %s.", settings.app_name)


_INDEX_NO_CACHE_HEADERS = {
    "Cache-Control": "no-store, no-cache, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


class _SafeAssetsStaticFiles(StaticFiles):
    """Serve built SPA assets, returning plain-text 404 instead of JSON for stale asset hashes."""

    async def get_response(self, path: str, scope) -> Response:
        try:
            response = await super().get_response(path, scope)
            if response.status_code == status.HTTP_200_OK:
                response.headers.setdefault(
                    "Cache-Control",
                    "public, max-age=31536000, immutable",
                )
            elif response.status_code == status.HTTP_404_NOT_FOUND:
                return PlainTextResponse(
                    content="Asset not found. Please hard-refresh the page.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            return response
        except (HTTPException, StarletteHTTPException) as exc:
            if exc.status_code == status.HTTP_404_NOT_FOUND:
                return PlainTextResponse(
                    content="Asset not found. Please hard-refresh the page.",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            raise


def _mount_frontend_spa(application: FastAPI, settings) -> None:
    """Serve built Vite SPA assets when frontend/dist exists (single-service Render mode)."""
    dist_root = FRONTEND_DIST_DIR.resolve()
    index_file = dist_root / "index.html"
    api_prefix_stripped = settings.api_v1_prefix.strip("/")

    if not index_file.is_file():
        @application.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
        def root_status() -> dict[str, str]:
            return {
                "service": settings.app_name,
                "status": "ok",
                "health": f"{settings.api_v1_prefix}/health",
            }
        return

    assets_dir = dist_root / "assets"
    if assets_dir.is_dir():
        application.mount(
            "/assets",
            _SafeAssetsStaticFiles(directory=assets_dir),
            name="frontend-assets",
        )

    @application.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    def serve_spa_root() -> FileResponse:
        return FileResponse(index_file, headers=_INDEX_NO_CACHE_HEADERS)

    @application.api_route(
        "/{full_path:path}",
        methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"],
        include_in_schema=False,
    )
    def serve_spa_routes(full_path: str, request: Request) -> FileResponse:
        normalized = full_path.lstrip("/")
        if (
            normalized == "api"
            or normalized.startswith("api/")
            or (api_prefix_stripped and normalized.startswith(api_prefix_stripped))
        ):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Not Found",
            )

        if request.method not in {"GET", "HEAD"}:
            raise HTTPException(
                status_code=status.HTTP_405_METHOD_NOT_ALLOWED,
                detail="Method Not Allowed",
            )

        candidate = (dist_root / normalized).resolve()
        if candidate.is_relative_to(dist_root) and candidate.is_file():
            return FileResponse(candidate)

        return FileResponse(index_file, headers=_INDEX_NO_CACHE_HEADERS)


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug,
        docs_url="/docs" if settings.enable_api_docs else None,
        redoc_url="/redoc" if settings.enable_api_docs else None,
        openapi_url="/openapi.json" if settings.enable_api_docs else None,
        lifespan=lifespan,
    )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        # Log only path and field locations/types — never raw input values or secrets.
        summary = [
            f"{'.'.join(str(part) for part in err.get('loc', ()))} ({err.get('type', 'invalid')})"
            for err in exc.errors()[:5]
        ]
        logger.warning(
            "Validation error (422) on %s %s: %s",
            request.method,
            request.url.path,
            ", ".join(summary),
        )
        return await request_validation_exception_handler(request, exc)

    @application.exception_handler(PyMongoError)
    async def pymongo_exception_handler(_: Request, exc: PyMongoError) -> JSONResponse:
        logger.error("Database operation failed (%s).", format_pymongo_error(exc))
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database service is temporarily unavailable."},
        )

    @application.exception_handler(EmailSendingError)
    async def email_sending_exception_handler(
        _: Request,
        exc: EmailSendingError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "message": exc.message,
                "error": {"code": exc.error_code},
            },
        )

    @application.exception_handler(CampaignError)
    async def campaign_exception_handler(
        _: Request,
        exc: CampaignError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "message": exc.message,
                "error": {"code": exc.error_code},
            },
        )

    @application.exception_handler(RagError)
    async def rag_exception_handler(
        _: Request,
        exc: RagError,
    ) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "success": False,
                "message": exc.message,
                "error": {"code": exc.error_code},
            },
        )

    if settings.trusted_hosts != ["*"]:
        application.add_middleware(
            TrustedHostMiddleware,
            allowed_hosts=settings.trusted_hosts,
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Request-ID"],
    )
    application.add_middleware(RequestLoggingMiddleware)

    @application.get("/health", include_in_schema=False)
    def root_health():
        return check_health()

    @application.get("/ready", include_in_schema=False)
    def root_ready(response: Response):
        return check_readiness(response)

    application.include_router(api_router, prefix=settings.api_v1_prefix)
    _mount_frontend_spa(application, settings)
    return application


app = create_application()
