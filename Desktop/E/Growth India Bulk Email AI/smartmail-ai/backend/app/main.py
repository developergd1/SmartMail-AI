"""FastAPI application entrypoint for SmartMail AI."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

from app.api.router import api_router
from app.core.config import get_settings
from app.core.database import close_mongo_connection, connect_to_mongo
from app.core.logging import configure_logging, logger
from app.middleware.request_logging import RequestLoggingMiddleware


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
    return application


app = create_application()
