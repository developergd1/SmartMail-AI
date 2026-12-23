"""MongoDB index definitions for SmartMail AI collections."""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database

from app.core.logging import logger
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    DOCUMENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    OAUTH_STATES_COLLECTION,
    PASSWORD_RESETS_COLLECTION,
    REFRESH_SESSIONS_COLLECTION,
    USERS_COLLECTION,
    WORKSPACES_COLLECTION,
)


def ensure_indexes(db: Database) -> None:
    """Create required unique, user-scoped, workspace-scoped, token, and TTL indexes."""
    # Users: unique normalized email, workspace_id, account_type, and status indexes.
    db[USERS_COLLECTION].create_indexes(
        [
            IndexModel([("email", ASCENDING)], unique=True, name="uq_users_email"),
            IndexModel([("workspace_id", ASCENDING)], unique=True, name="uq_users_workspace_id"),
            IndexModel([("account_type", ASCENDING)], name="idx_users_account_type"),
            IndexModel([("status", ASCENDING)], name="idx_users_status"),
        ]
    )

    # Workspaces: one unique workspace per owner_user_id.
    db[WORKSPACES_COLLECTION].create_indexes(
        [
            IndexModel([("owner_user_id", ASCENDING)], unique=True, name="uq_workspaces_owner_user_id"),
            IndexModel([("status", ASCENDING)], name="idx_workspaces_status"),
        ]
    )

    # Refresh sessions: unique token_hash + user_id lookup + TTL expiry cleanup.
    db[REFRESH_SESSIONS_COLLECTION].create_indexes(
        [
            IndexModel([("token_hash", ASCENDING)], unique=True, name="uq_refresh_sessions_token_hash"),
            IndexModel([("user_id", ASCENDING)], name="idx_refresh_sessions_user_id"),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_refresh_sessions_expires_at",
            ),
        ]
    )

    # Password resets: unique token_hash + user_id lookup + TTL expiry cleanup.
    db[PASSWORD_RESETS_COLLECTION].create_indexes(
        [
            IndexModel([("token_hash", ASCENDING)], unique=True, name="uq_password_resets_token_hash"),
            IndexModel([("user_id", ASCENDING)], name="idx_password_resets_user_id"),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_password_resets_expires_at",
            ),
        ]
    )

    # Email accounts (Phase 3 & Phase 4): workspace-scoped provider + normalized email uniqueness.
    # Drop legacy Phase 3 index if present so compound provider uniqueness takes precedence.
    existing_email_idx = db[EMAIL_ACCOUNTS_COLLECTION].index_information()
    if "uq_email_accounts_workspace_email" in existing_email_idx:
        db[EMAIL_ACCOUNTS_COLLECTION].drop_index("uq_email_accounts_workspace_email")

    db[EMAIL_ACCOUNTS_COLLECTION].create_indexes(
        [
            IndexModel([("workspace_id", ASCENDING)], name="idx_email_accounts_workspace_id"),
            IndexModel([("owner_user_id", ASCENDING)], name="idx_email_accounts_owner_user_id"),
            IndexModel([("provider", ASCENDING)], name="idx_email_accounts_provider"),
            IndexModel([("email_address", ASCENDING)], name="idx_email_accounts_email_address"),
            IndexModel(
                [
                    ("workspace_id", ASCENDING),
                    ("provider", ASCENDING),
                    ("email_address", ASCENDING),
                ],
                unique=True,
                name="uq_email_accounts_workspace_provider_email",
            ),
        ]
    )

    # OAuth states: short-lived single-use PKCE state tokens.
    db[OAUTH_STATES_COLLECTION].create_indexes(
        [
            IndexModel([("state_hash", ASCENDING)], unique=True, name="uq_oauth_states_state_hash"),
            IndexModel([("workspace_id", ASCENDING)], name="idx_oauth_states_workspace_id"),
            IndexModel(
                [("expires_at", ASCENDING)],
                expireAfterSeconds=0,
                name="ttl_oauth_states_expires_at",
            ),
        ]
    )

    # Activity logs: workspace-scoped chronological index.
    db[ACTIVITY_LOGS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_activity_logs_workspace_created_at",
            ),
        ]
    )

    # Documents (Phase 5): workspace-scoped metadata, filtering, sorting, and lifecycle indexes.
    db[DOCUMENTS_COLLECTION].create_indexes(
        [
            IndexModel([("workspace_id", ASCENDING)], name="idx_documents_workspace_id"),
            IndexModel([("owner_user_id", ASCENDING)], name="idx_documents_owner_user_id"),
            IndexModel([("created_at", DESCENDING)], name="idx_documents_created_at"),
            IndexModel([("document_status", ASCENDING)], name="idx_documents_status"),
            IndexModel([("is_deleted", ASCENDING)], name="idx_documents_is_deleted"),
            IndexModel(
                [
                    ("workspace_id", ASCENDING),
                    ("is_deleted", ASCENDING),
                    ("document_status", ASCENDING),
                    ("created_at", DESCENDING),
                ],
                name="idx_documents_workspace_active_status_created",
            ),
            IndexModel(
                [
                    ("workspace_id", ASCENDING),
                    ("is_deleted", ASCENDING),
                    ("file_extension", ASCENDING),
                ],
                name="idx_documents_workspace_active_ext",
            ),
        ]
    )

    logger.info(
        "Verified MongoDB indexes for Phase 2, Phase 3, Phase 4, and Phase 5 collections."
    )
