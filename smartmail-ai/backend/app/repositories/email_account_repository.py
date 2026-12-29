"""Workspace-scoped repositories for OAuth PKCE state and email accounts."""

from datetime import datetime
from typing import Any
from uuid import uuid4

from pymongo import DESCENDING
from pymongo.collection import Collection
from pymongo.database import Database

from app.core.database import require_database
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    OAUTH_STATES_COLLECTION,
)
from app.models.enums import EmailAccountStatus, EmailProvider, SmtpEncryptionType
from app.repositories.base import WorkspaceScopedRepository
from app.utils.datetime import utc_now


class OAuthStateRepository:
    """Manages short-lived, single-use OAuth state and PKCE verifier records."""

    def __init__(self, database: Database | None = None) -> None:
        self._override_db = database

    @property
    def collection(self) -> Collection:
        db = self._override_db if self._override_db is not None else require_database()
        return db[OAUTH_STATES_COLLECTION]

    def create_state(
        self,
        *,
        state_hash: str,
        provider: EmailProvider,
        workspace_id: str,
        owner_user_id: str,
        code_verifier: str,
        redirect_uri: str,
        expires_at: datetime,
        frontend_origin: str | None = None,
    ) -> dict[str, Any]:
        doc = {
            "_id": str(uuid4()),
            "state_hash": state_hash,
            "provider": str(provider),
            "workspace_id": workspace_id,
            "owner_user_id": owner_user_id,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "frontend_origin": frontend_origin,
            "expires_at": expires_at,
            "created_at": utc_now(),
        }
        self.collection.insert_one(doc)
        return doc

    def consume_state_atomic(
        self,
        *,
        state_hash: str,
        provider: EmailProvider,
    ) -> dict[str, Any] | None:
        """Atomically fetch and delete an OAuth state entry so it can only be used once."""
        return self.collection.find_one_and_delete(
            {"state_hash": state_hash, "provider": str(provider)}
        )


class EmailAccountRepository(WorkspaceScopedRepository):
    """Stores and queries connected email accounts strictly scoped to `workspace_id`."""

    collection_name = EMAIL_ACCOUNTS_COLLECTION

    _PUBLIC_PROJECTION: dict[str, int] = {
        "encrypted_access_token": 0,
        "encrypted_refresh_token": 0,
        "encrypted_smtp_password": 0,
    }

    def list_accounts(self, workspace_id: str) -> list[dict[str, Any]]:
        cursor = self.collection.find(
            self._scope_filter(workspace_id),
            self._PUBLIC_PROJECTION,
        ).sort("created_at", DESCENDING)
        return list(cursor)

    def find_account_public(
        self,
        workspace_id: str,
        account_id: str,
    ) -> dict[str, Any] | None:
        return self.collection.find_one(
            self._scope_filter(workspace_id, {"_id": account_id}),
            self._PUBLIC_PROJECTION,
        )

    def find_account_with_credentials(
        self,
        workspace_id: str,
        account_id: str,
    ) -> dict[str, Any] | None:
        """Internal lookup including encrypted credentials for token/validation operations."""
        return self.find_one_in_tenant(workspace_id, {"_id": account_id})

    def find_one_in_tenant(
        self,
        workspace_id: str,
        extra_filter: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        return self.find_one_in_workspace(workspace_id, extra_filter)

    def find_by_provider_and_email(
        self,
        workspace_id: str,
        provider: EmailProvider,
        normalized_email: str,
    ) -> dict[str, Any] | None:
        return self.find_one_in_workspace(
            workspace_id,
            {"provider": str(provider), "email_address": normalized_email},
        )

    def upsert_oauth_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        provider: EmailProvider,
        email_address: str,
        display_name: str,
        encrypted_access_token: str,
        encrypted_refresh_token: str | None,
        token_expires_at: datetime | None,
        scopes: list[str],
    ) -> dict[str, Any]:
        """Create or reconnect an OAuth email account, preserving existing refresh token if omitted."""
        now = utc_now()
        existing = self.find_by_provider_and_email(workspace_id, provider, email_address)

        if existing is None:
            account_id = str(uuid4())
            doc = {
                "_id": account_id,
                "workspace_id": workspace_id,
                "owner_user_id": owner_user_id,
                "provider": str(provider),
                "email_address": email_address,
                "display_name": display_name,
                "account_status": str(EmailAccountStatus.CONNECTED),
                "encrypted_access_token": encrypted_access_token,
                "encrypted_refresh_token": encrypted_refresh_token,
                "token_expires_at": token_expires_at,
                "scopes": scopes,
                "connected_at": now,
                "last_validated_at": now,
                "last_error_code": None,
                "created_at": now,
                "updated_at": now,
            }
            self.collection.insert_one(doc)
        else:
            account_id = existing["_id"]
            update_fields: dict[str, Any] = {
                "owner_user_id": owner_user_id,
                "display_name": display_name,
                "account_status": str(EmailAccountStatus.CONNECTED),
                "encrypted_access_token": encrypted_access_token,
                "token_expires_at": token_expires_at,
                "scopes": scopes,
                "connected_at": existing.get("connected_at") or now,
                "last_validated_at": now,
                "last_error_code": None,
                "updated_at": now,
            }
            # Preserve existing refresh token if provider did not return a new one.
            if encrypted_refresh_token is not None:
                update_fields["encrypted_refresh_token"] = encrypted_refresh_token

            self.update_one_in_workspace(
                workspace_id,
                {"_id": account_id},
                {"$set": update_fields},
            )

        return self.find_account_public(workspace_id, account_id)  # type: ignore[return-value]

    def upsert_smtp_account(
        self,
        *,
        workspace_id: str,
        owner_user_id: str,
        email_address: str,
        display_name: str,
        smtp_host: str,
        smtp_port: int,
        smtp_encryption: SmtpEncryptionType,
        smtp_username: str,
        encrypted_smtp_password: str,
        existing_id: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        if existing_id is None:
            account_id = str(uuid4())
            doc = {
                "_id": account_id,
                "workspace_id": workspace_id,
                "owner_user_id": owner_user_id,
                "provider": str(EmailProvider.SMTP),
                "email_address": email_address,
                "display_name": display_name,
                "account_status": str(EmailAccountStatus.CONNECTED),
                "smtp_host": smtp_host,
                "smtp_port": smtp_port,
                "smtp_encryption": str(smtp_encryption),
                "smtp_username": smtp_username,
                "encrypted_smtp_password": encrypted_smtp_password,
                "connected_at": now,
                "last_validated_at": now,
                "last_error_code": None,
                "created_at": now,
                "updated_at": now,
            }
            self.collection.insert_one(doc)
        else:
            account_id = existing_id
            self.update_one_in_workspace(
                workspace_id,
                {"_id": account_id},
                {
                    "$set": {
                        "owner_user_id": owner_user_id,
                        "display_name": display_name,
                        "account_status": str(EmailAccountStatus.CONNECTED),
                        "smtp_host": smtp_host,
                        "smtp_port": smtp_port,
                        "smtp_encryption": str(smtp_encryption),
                        "smtp_username": smtp_username,
                        "encrypted_smtp_password": encrypted_smtp_password,
                        "connected_at": now,
                        "last_validated_at": now,
                        "last_error_code": None,
                        "updated_at": now,
                    }
                },
            )
        return self.find_account_public(workspace_id, account_id)  # type: ignore[return-value]

    def update_oauth_tokens(
        self,
        *,
        workspace_id: str,
        account_id: str,
        encrypted_access_token: str,
        encrypted_refresh_token: str | None,
        token_expires_at: datetime | None,
    ) -> dict[str, Any] | None:
        now = utc_now()
        updates: dict[str, Any] = {
            "encrypted_access_token": encrypted_access_token,
            "token_expires_at": token_expires_at,
            "account_status": str(EmailAccountStatus.CONNECTED),
            "last_validated_at": now,
            "last_error_code": None,
            "updated_at": now,
        }
        if encrypted_refresh_token is not None:
            updates["encrypted_refresh_token"] = encrypted_refresh_token

        self.update_one_in_workspace(workspace_id, {"_id": account_id}, {"$set": updates})
        return self.find_account_public(workspace_id, account_id)

    def update_status(
        self,
        *,
        workspace_id: str,
        account_id: str,
        status: EmailAccountStatus,
        error_code: str | None = None,
        validated_at: datetime | None = None,
        clear_access_token: bool = False,
    ) -> dict[str, Any] | None:
        now = utc_now()
        updates: dict[str, Any] = {
            "account_status": str(status),
            "last_error_code": error_code,
            "updated_at": now,
        }
        if validated_at is not None:
            updates["last_validated_at"] = validated_at
        if clear_access_token:
            updates["encrypted_access_token"] = None
            updates["token_expires_at"] = None

        self.update_one_in_workspace(workspace_id, {"_id": account_id}, {"$set": updates})
        return self.find_account_public(workspace_id, account_id)

    def set_default_account(
        self,
        *,
        workspace_id: str,
        account_id: str,
    ) -> dict[str, Any] | None:
        now = utc_now()
        self.collection.update_many(
            self._scope_filter(workspace_id),
            {"$set": {"is_default": False}},
        )
        self.update_one_in_workspace(
            workspace_id,
            {"_id": account_id},
            {"$set": {"is_default": True, "updated_at": now}},
        )
        return self.find_account_public(workspace_id, account_id)

    def disconnect_account(
        self,
        *,
        workspace_id: str,
        account_id: str,
    ) -> dict[str, Any] | None:
        """Disable account and permanently wipe all encrypted credentials."""
        now = utc_now()
        self.update_one_in_workspace(
            workspace_id,
            {"_id": account_id},
            {
                "$set": {
                    "account_status": str(EmailAccountStatus.DISCONNECTED),
                    "is_default": False,
                    "encrypted_access_token": None,
                    "encrypted_refresh_token": None,
                    "encrypted_smtp_password": None,
                    "token_expires_at": None,
                    "last_error_code": None,
                    "updated_at": now,
                }
            },
        )
        return self.find_account_public(workspace_id, account_id)


def record_workspace_activity(
    db: Database,
    *,
    workspace_id: str,
    activity_type: str,
    description: str,
) -> None:
    """Append a non-sensitive workspace activity log entry for the dashboard."""
    db[ACTIVITY_LOGS_COLLECTION].insert_one(
        {
            "_id": str(uuid4()),
            "workspace_id": workspace_id,
            "activity_type": activity_type,
            "description": description,
            "created_at": utc_now(),
        }
    )
