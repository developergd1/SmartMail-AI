"""Repository for independent user workspaces."""

from typing import Any
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import WORKSPACES_COLLECTION
from app.models.enums import AccountStatus
from app.utils.datetime import utc_now


class WorkspaceRepository:
    """Encapsulates MongoDB persistence for the `workspaces` collection."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def collection(self) -> Collection:
        db = self._override_db if self._override_db is not None else require_database()
        return db[WORKSPACES_COLLECTION]

    def create(self, document: dict[str, Any]) -> dict[str, Any]:
        self.collection.insert_one(document)
        return document

    def find_by_id_owned(
        self,
        workspace_id: str,
        owner_user_id: str,
    ) -> dict[str, Any] | None:
        """Fetch a workspace strictly enforcing both workspace_id and owner_user_id."""
        return self.collection.find_one(
            {"_id": workspace_id, "owner_user_id": owner_user_id}
        )

    def find_by_owner(self, owner_user_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"owner_user_id": owner_user_id})

    def update_status_by_owner(
        self,
        owner_user_id: str,
        status: AccountStatus,
    ) -> None:
        self.collection.update_one(
            {"owner_user_id": owner_user_id},
            {"$set": {"status": str(status), "updated_at": utc_now()}},
        )

    def delete_by_id(self, workspace_id: str) -> int:
        result = self.collection.delete_one({"_id": workspace_id})
        return result.deleted_count
