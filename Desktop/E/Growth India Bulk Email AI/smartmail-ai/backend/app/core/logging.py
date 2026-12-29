"""Centralized logging configuration for SmartMail AI."""

import logging
import sys

from app.core.config import get_settings


def configure_logging() -> logging.Logger:
    """Configure root logging level and formatting."""
    settings = get_settings()
    level = logging.DEBUG if settings.app_debug else logging.INFO

    logging.basicConfig(
        level=level,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout)],
        force=True,
    )

    # Reduce noisy third-party driver debug chatter in dev mode.
    logging.getLogger("pymongo").setLevel(logging.WARNING)
    return logging.getLogger("smartmail_ai")


logger = logging.getLogger("smartmail_ai")
