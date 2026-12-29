"""FastAPI application entrypoint for SmartMail AI."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pymongo.errors import PyMongoError

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import close_mongo_connection, connect_to_mongo
from app.core.logging import configure_logging, logger
from app.middleware.request_logging import RequestLoggingMiddleware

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
    connect_to_mongo()
    yield
    close_mongo_connection()
    logger.info("Stopped %s.", settings.app_name)


def _mount_frontend_spa(application: FastAPI, settings) -> None:
    """Serve built Vite SPA assets when frontend/dist exists (single-service Render mode)."""
    dist_root = FRONTEND_DIST_DIR.resolve()
    index_file = dist_root / "index.html"
    api_prefix_stripped = settings.api_v1_prefix.strip("/")

    if not index_file.is_file():
        @application.get("/", include_in_schema=False)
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
            StaticFiles(directory=assets_dir),
            name="frontend-assets",
        )

    @application.get("/", include_in_schema=False)
    def serve_spa_root() -> FileResponse:
        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})

    @application.get("/{full_path:path}", include_in_schema=False)
    def serve_spa_routes(full_path: str) -> FileResponse:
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

        candidate = (dist_root / normalized).resolve()
        if candidate.is_relative_to(dist_root) and candidate.is_file():
            return FileResponse(candidate)

        return FileResponse(index_file, headers={"Cache-Control": "no-cache"})


def create_application() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        debug=settings.app_debug,
        lifespan=lifespan,
    )

    @application.exception_handler(PyMongoError)
    async def pymongo_exception_handler(_: Request, exc: PyMongoError) -> JSONResponse:
        logger.error("Database operation failed (%s).", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "Database service is temporarily unavailable."},
        )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    application.add_middleware(RequestLoggingMiddleware)

    application.include_router(api_router, prefix=settings.api_v1_prefix)
    _mount_frontend_spa(application, settings)
    return application


app = create_application()
