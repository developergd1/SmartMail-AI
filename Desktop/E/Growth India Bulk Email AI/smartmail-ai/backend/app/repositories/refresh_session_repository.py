"""Repository for refresh token sessions with rotation and revocation."""

from typing import Any
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import REFRESH_SESSIONS_COLLECTION
from app.utils.datetime import utc_now


class RefreshSessionRepository:
    """Encapsulates MongoDB persistence for the `refresh_sessions` collection."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def collection(self) -> Collection:
        db = self._override_db if self._override_db is not None else require_database()
        return db[REFRESH_SESSIONS_COLLECTION]

    def create(self, document: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(document)
        return document

    def find_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        return self.collection.find_one({"token_hash": token_hash})

    def find_by_id(self, session_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"_id": session_id})

    def mark_rotated_atomic(
        self,
        session_id: str,
        *,
        replaced_by_session_id: str,
    ) -> bool:
        now = utc_now()
        result = self.collection.update_one(
            {"_id": session_id, "revoked_at": None},
            {
                "$set": {
                    "revoked_at": now,
                    "last_used_at": now,
                    "replaced_by_session_id": replaced_by_session_id,
                }
            },
        )
        return result.modified_count == 1

    def revoke_session(self, session_id: str) -> int:
        result = self.collection.update_one(
            {"_id": session_id, "revoked_at": None},
            {"$set": {"revoked_at": utc_now()}},
        )
        return result.modified_count

    def revoke_all_for_user(self, user_id: str) -> int:
        result = self.collection.update_many(
            {"user_id": user_id, "revoked_at": None},
            {"$set": {"revoked_at": utc_now()}},
        )
        return result.modified_count
