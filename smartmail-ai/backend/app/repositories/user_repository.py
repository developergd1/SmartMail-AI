"""Repository for user accounts and Super Admin platform queries."""

from typing import Any
from pymongo import DESCENDING
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import USERS_COLLECTION
from app.models.enums import AccountStatus, AccountType, ApprovalStatus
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
        allowed_fields = {
            "full_name",
            "company_name",
            "phone_number",
            "timezone",
            "preferences",
        }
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

    def anonymize_and_suspend_self(
        self,
        *,
        user_id: str,
        workspace_id: str,
    ) -> None:
        now = utc_now()
        self.collection.update_one(
            {"_id": user_id, "workspace_id": workspace_id},
            {
                "$set": {
                    "full_name": "Deleted User",
                    "email": f"deleted_{user_id}@deleted.smartmail.local",
                    "company_name": None,
                    "phone_number": None,
                    "status": str(AccountStatus.SUSPENDED),
                    "deleted_at": now,
                    "updated_at": now,
                }
            },
        )

    def delete_by_id(self, user_id: str) -> int:
        result = self.collection.delete_one({"_id": user_id})
        return result.deleted_count

    # Platform Super Admin queries
    def list_all_users(
        self,
        *,
        approval_status: ApprovalStatus | None = None,
    ) -> list[dict[str, Any]]:
        query: dict[str, Any] = {}
        if approval_status is not None:
            query["account_type"] = {"$ne": str(AccountType.SUPER_ADMIN)}
            if approval_status == ApprovalStatus.PENDING:
                query["$or"] = [
                    {"approval_status": str(ApprovalStatus.PENDING)},
                    {"approval_status": {"$exists": False}},
                    {"approval_status": None},
                ]
            else:
                query["approval_status"] = str(approval_status)
        return list(self.collection.find(query).sort("created_at", DESCENDING))

    def list_pending_approvals(self) -> list[dict[str, Any]]:
        return list(
            self.collection.find(
                {
                    "account_type": {"$ne": str(AccountType.SUPER_ADMIN)},
                    "$or": [
                        {"approval_status": str(ApprovalStatus.PENDING)},
                        {"approval_status": {"$exists": False}},
                        {"approval_status": None},
                    ],
                }
            ).sort("approval_requested_at", DESCENDING)
        )

    def ensure_approval_pending(self, user_id: str) -> dict[str, Any] | None:
        """Ensure an unapproved user has a pending approval record for admin review."""
        now = utc_now()
        self.collection.update_one(
            {
                "_id": user_id,
                "$or": [
                    {"approval_status": {"$exists": False}},
                    {"approval_status": None},
                ],
            },
            {
                "$set": {
                    "approval_status": str(ApprovalStatus.PENDING),
                    "approval_requested_at": now,
                    "updated_at": now,
                }
            },
        )
        return self.find_by_id_global(user_id)

    def request_reapproval(self, user_id: str) -> dict[str, Any] | None:
        """Set a user's approval status back to pending with a fresh request timestamp."""
        now = utc_now()
        self.collection.update_one(
            {"_id": user_id},
            {
                "$set": {
                    "approval_status": str(ApprovalStatus.PENDING),
                    "approval_requested_at": now,
                    "approved_at": None,
                    "approved_by": None,
                    "approval_note": None,
                    "updated_at": now,
                }
            },
        )
        return self.find_by_id_global(user_id)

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

    def update_approval_status_by_id(
        self,
        user_id: str,
        *,
        approval_status: ApprovalStatus,
        admin_user_id: str,
        note: str | None = None,
    ) -> dict[str, Any] | None:
        now = utc_now()
        cleaned_note = note.strip() if isinstance(note, str) and note.strip() else None
        updates: dict[str, Any] = {
            "approval_status": str(approval_status),
            "approved_by": admin_user_id,
            "approval_note": cleaned_note,
            "updated_at": now,
        }
        if approval_status == ApprovalStatus.APPROVED:
            updates["approved_at"] = now
        elif approval_status == ApprovalStatus.PENDING:
            updates["approved_at"] = None
            updates["approved_by"] = None
            updates["approval_requested_at"] = now
        else:
            updates["approved_at"] = None

        self.collection.update_one({"_id": user_id}, {"$set": updates})
        return self.find_by_id_global(user_id)
