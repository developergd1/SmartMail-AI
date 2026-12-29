"""Non-blocking admin-visible user activity event logger."""

import logging
from uuid import uuid4

from pymongo.database import Database

from app.core.database import get_database
from app.models.collections import USER_ACTIVITY_EVENTS_COLLECTION
from app.utils.datetime import utc_now

_logger = logging.getLogger("smartmail_ai.activity")


def record_user_activity_event(
    *,
    user_id: str,
    workspace_id: str,
    activity_type: str,
    description: str,
    database: Database | None = None,
) -> None:
    """Append a non-sensitive user activity event for Platform Admin visibility."""
    try:
        db = database if database is not None else get_database()
        if db is None:
            return
        db[USER_ACTIVITY_EVENTS_COLLECTION].insert_one(
            {
                "_id": str(uuid4()),
                "user_id": user_id,
                "workspace_id": workspace_id,
                "activity_type": activity_type,
                "description": description[:500],
                "created_at": utc_now(),
            }
        )
    except Exception as exc:  # pragma: no cover - telemetry must never fail requests
        _logger.warning("Failed to record user activity event (%s).", type(exc).__name__)
