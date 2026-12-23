"""Workspace-scoped MongoDB repository base enforcing user workspace isolation."""

from typing import Any
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database


class WorkspaceScopedRepository:
    """Enforces mandatory `workspace_id` filtering on every workspace-owned operation."""

    collection_name: str = ""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def db(self) -> Database:
        return self._override_db if self._override_db is not None else require_database()

    @property
    def collection(self) -> Collection:
        if not self.collection_name:
            raise ValueError("Repository subclass must define collection_name.")
        return self.db[self.collection_name]

    @staticmethod
    def _scope_filter(
        workspace_id: str,
        extra_filter: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if not workspace_id or not isinstance(workspace_id, str) or not workspace_id.strip():
            raise ValueError("Workspace-scoped operations require a valid workspace_id.")
        scoped: dict[str, Any] = dict(extra_filter or {})
        scoped["workspace_id"] = workspace_id
        return scoped

    def find_one_in_workspace(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        return self.collection.find_one(self._scope_filter(workspace_id, extra_filter))

    def find_many_in_workspace(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any] | None = None,
        sort: list[tuple[str, int]] | None = None,
    ) -> list[dict[str, Any]]:
        cursor = self.collection.find(self._scope_filter(workspace_id, extra_filter))
        if sort:
            cursor = cursor.sort(sort)
        return list(cursor)

    def count_in_workspace(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any] | None = None,
    ) -> int:
        return self.collection.count_documents(
            self._scope_filter(workspace_id, extra_filter)
        )

    def update_one_in_workspace(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any],
        update: dict[str, Any],
    ) -> int:
        result = self.collection.update_one(
            self._scope_filter(workspace_id, extra_filter),
            update,
        )
        return result.modified_count

    def delete_one_in_workspace(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any],
    ) -> int:
        result = self.collection.delete_one(
            self._scope_filter(workspace_id, extra_filter)
        )
        return result.deleted_count
