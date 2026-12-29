"""Centralized logging configuration with request correlation IDs for SmartMail AI."""

from contextvars import ContextVar
import logging
import sys

from app.core.config import get_settings

request_id_ctx: ContextVar[str] = ContextVar("smartmail_request_id", default="-")


class RequestIdFilter(logging.Filter):
    """Injects the current correlation request_id into every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_ctx.get()
        return True


def configure_logging() -> logging.Logger:
    """Configure root logging level, format, and correlation ID filter."""
    settings = get_settings()
    level = logging.DEBUG if settings.app_debug else logging.INFO

    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RequestIdFilter())

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | req=%(request_id)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[handler],
        force=True,
    )

    logging.getLogger("pymongo").setLevel(logging.WARNING)
    return logging.getLogger("smartmail_ai")


logger = logging.getLogger("smartmail_ai")
