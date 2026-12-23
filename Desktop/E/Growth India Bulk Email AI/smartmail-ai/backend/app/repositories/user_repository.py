"""Repository for user accounts and Super Admin platform queries."""

from typing import Any
from pymongo import DESCENDING
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import USERS_COLLECTION
from app.models.enums import AccountStatus
from app.utils.datetime import utc_now


class UserRepository:
    """Encapsulates MongoDB persistence for the `users` collection."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def collection(self) -> Collection:
        db = self._override_db if self._override_db is not None else require_database()
        return db[USERS_COLLECTION]

    def find_by_email(self, normalized_email: str) -> dict[str, Any] | None:
        return self.collection.find_one({"email": normalized_email})

    def find_by_id_global(self, user_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"_id": user_id})

    def find_self(self, user_id: str, workspace_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"_id": user_id, "workspace_id": workspace_id})

    def create(self, document: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(document)
        return document

    def update_self_profile(
        self,
        *,
        user_id: str,
        workspace_id: str,
        updates: dict[str, Any],
    ) -> dict[str, Any] | None:
        allowed_fields = {"full_name", "company_name"}
        sanitized = {
            key: value for key, value in updates.items() if key in allowed_fields
        }
        sanitized["updated_at"] = utc_now()

        self.collection.update_one(
            {"_id": user_id, "workspace_id": workspace_id},
            {"$set": sanitized},
        )
        return self.find_self(user_id, workspace_id)

    def update_password(self, user_id: str, password_hash: str) -> int:
        result = self.collection.update_one(
            {"_id": user_id},
            {"$set": {"password_hash": password_hash, "updated_at": utc_now()}},
        )
        return result.modified_count

    def touch_last_login(self, user_id: str) -> None:
        now = utc_now()
        self.collection.update_one(
            {"_id": user_id},
            {"$set": {"last_login_at": now, "updated_at": now}},
        )

    def delete_by_id(self, user_id: str) -> int:
        result = self.collection.delete_one({"_id": user_id})
        return result.deleted_count

    # Platform Super Admin queries
    def list_all_users(self) -> list[dict[str, Any]]:
        return list(self.collection.find({}).sort("created_at", DESCENDING))

    def update_status_by_id(
        self,
        user_id: str,
        status: AccountStatus,
    ) -> dict[str, Any] | None:
        self.collection.update_one(
            {"_id": user_id},
            {"$set": {"status": str(status), "updated_at": utc_now()}},
        )
        return self.find_by_id_global(user_id)
