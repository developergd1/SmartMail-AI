"""Repository for single-use password reset tokens."""

from typing import Any
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import PASSWORD_RESETS_COLLECTION
from app.utils.datetime import utc_now


class PasswordResetRepository:
    """Encapsulates MongoDB persistence for the `password_resets` collection."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def collection(self) -> Collection:
        db = self._override_db if self._override_db is not None else require_database()
        return db[PASSWORD_RESETS_COLLECTION]

    def create(self, document: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(document)
        return document

    def invalidate_unused_for_user(self, user_id: str) -> int:
        result = self.collection.update_many(
            {"user_id": user_id, "used_at": None},
            {"$set": {"used_at": utc_now()}},
        )
        return result.modified_count

    def find_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        return self.collection.find_one({"token_hash": token_hash})

    def mark_used_atomic(self, reset_id: str) -> bool:
        result = self.collection.update_one(
            {"_id": reset_id, "used_at": None},
            {"$set": {"used_at": utc_now()}},
        )
        return result.modified_count == 1
