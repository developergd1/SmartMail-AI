"""Workspace-scoped MongoDB repository for suppressions and unsubscribe records."""

from typing import Any
from uuid import uuid4

from pymongo.database import Database
from pymongo.errors import DuplicateKeyError

from app.models.collections import EMAIL_SUPPRESSIONS_COLLECTION
from app.models.enums import SuppressionReason
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now


class SuppressionRepository(WorkspaceScopedRepository):
    """Stores workspace-isolated suppressed / unsubscribed email addresses."""

    collection_name = EMAIL_SUPPRESSIONS_COLLECTION

    def __init__(self, database: Database | None = None) -> None:
        super().__init__(database)

    @staticmethod
    def normalize(email: str) -> str:
        return email.strip().lower()

    def is_suppressed(self, workspace_id: str, email: str) -> bool:
        normalized = self.normalize(email)
        return (
            self.find_one_in_workspace(
                workspace_id,
                {"normalized_email": normalized},
            )
            is not None
        )

    def get_suppressed_set(self, workspace_id: str, emails: list[str] | None = None) -> set[str]:
        extra: dict[str, Any] = {}
        if emails:
            normalized = [self.normalize(e) for e in emails if e and e.strip()]
            if not normalized:
                return set()
            extra["normalized_email"] = {"$in": normalized}
        docs = self.find_many_in_workspace(workspace_id, extra)
        return {str(doc["normalized_email"]) for doc in docs if doc.get("normalized_email")}

    def upsert_suppression(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email: str,
        reason: SuppressionReason,
        source: str,
        campaign_id: str | None = None,
    ) -> dict[str, Any]:
        normalized = self.normalize(email)
        now = utc_now()
        existing = self.find_one_in_workspace(workspace_id, {"normalized_email": normalized})
        if existing is not None:
            self.update_one_in_workspace(
                workspace_id,
                {"_id": existing["_id"]},
                {
                    "$set": {
                        "reason": str(reason),
                        "source": source,
                        "campaign_id": campaign_id or existing.get("campaign_id"),
                        "updated_at": now,
                    }
                },
            )
            return self.find_one_in_workspace(workspace_id, {"_id": existing["_id"]}) or existing

        doc = {
            "_id": str(uuid4()),
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "email": email.strip(),
            "normalized_email": normalized,
            "reason": str(reason),
            "source": source,
            "campaign_id": campaign_id,
            "created_at": now,
            "updated_at": now,
        }
        try:
            self.collection.insert_one(doc)
        except DuplicateKeyError:
            found = self.find_one_in_workspace(workspace_id, {"normalized_email": normalized})
            if found:
                return found
            raise
        return doc

    def list_suppressions(self, workspace_id: str, *, limit: int = 200) -> list[dict[str, Any]]:
        cursor = (
            self.collection.find(self._scope_filter(workspace_id))
            .sort([("created_at", -1)])
            .limit(limit)
        )
        return list(cursor)

    def remove_suppression(self, workspace_id: str, suppression_id: str) -> bool:
        return self.delete_one_in_workspace(workspace_id, {"_id": suppression_id}) > 0
