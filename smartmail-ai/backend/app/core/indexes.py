"""MongoDB index definitions for SmartMail AI collections."""

from pymongo import ASCENDING, DESCENDING, IndexModel
from pymongo.database import Database
from pymongo.errors import OperationFailure

from app.core.logging import logger
from app.models.collections import (
    ACTIVITY_LOGS_COLLECTION,
    AI_CONVERSATIONS_COLLECTION,
    CAMPAIGN_DELIVERIES_COLLECTION,
    CAMPAIGN_IMPORTS_COLLECTION,
    CAMPAIGN_JOBS_COLLECTION,
    CAMPAIGN_RECIPIENTS_COLLECTION,
    DATASET_RECIPIENTS_COLLECTION,
    DOCUMENTS_COLLECTION,
    EMAIL_ACCOUNTS_COLLECTION,
    EMAIL_CAMPAIGNS_COLLECTION,
    EMAIL_HISTORY_COLLECTION,
    EMAIL_SUPPRESSIONS_COLLECTION,
    ENRICHMENT_RECORDS_COLLECTION,
    KNOWLEDGE_CHUNKS_COLLECTION,
    OAUTH_STATES_COLLECTION,
    PASSWORD_RESETS_COLLECTION,
    REFRESH_SESSIONS_COLLECTION,
    UPLOADED_DATASETS_COLLECTION,
    USER_ACTIVITY_EVENTS_COLLECTION,
    USERS_COLLECTION,
    WORKSPACES_COLLECTION,
)


def _create_indexes_safe(db: Database, collection_name: str, indexes: list[IndexModel]) -> None:
    """Create indexes without crashing startup if an existing collection index has conflicting options."""
    try:
        db[collection_name].create_indexes(indexes)
    except OperationFailure as exc:
        if getattr(exc, "code", None) in {85, 86}:
            logger.warning(
                "Index conflict on collection '%s' (code=%s); continuing with existing indexes.",
                collection_name,
                getattr(exc, "code", None),
            )
            return
        raise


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
            IndexModel(
                [("created_at", DESCENDING)],
                name="idx_activity_logs_created_at",
            ),
        ]
    )

    # Admin-visible user activity events (auth, AI assistant, settings).
    db[USER_ACTIVITY_EVENTS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_user_activity_events_workspace_created_at",
            ),
            IndexModel(
                [("user_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_user_activity_events_user_created_at",
            ),
            IndexModel(
                [("created_at", DESCENDING)],
                name="idx_user_activity_events_created_at",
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

    # Email sending history (Phase 7 & Phase 8): workspace-scoped filtering, sorting, and idempotency indexes.
    _create_indexes_safe(
        db,
        EMAIL_HISTORY_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_email_history_workspace_created_at",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("owner_user_id", ASCENDING), ("status", ASCENDING)],
                name="idx_email_history_workspace_owner_status",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("provider", ASCENDING), ("created_at", DESCENDING)],
                name="idx_email_history_workspace_provider_created",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("email_account_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_email_history_workspace_account_created",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("is_deleted", ASCENDING), ("created_at", DESCENDING)],
                name="idx_email_history_workspace_deleted_created",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("idempotency_key", ASCENDING)],
                unique=True,
                partialFilterExpression={"idempotency_key": {"$type": "string"}},
                name="uq_email_history_workspace_idempotency",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("campaign_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_email_history_workspace_campaign_created",
            ),
            IndexModel(
                [("status", ASCENDING), ("scheduled_at", ASCENDING)],
                name="idx_email_history_status_scheduled_at",
            ),
        ]
    )

    # Bulk campaigns: workspace-scoped status and created_at queries.
    db[EMAIL_CAMPAIGNS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_campaigns_workspace_created",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("status", ASCENDING), ("created_at", DESCENDING)],
                name="idx_campaigns_workspace_status_created",
            ),
        ]
    )

    # Campaign recipients: paginated workspace+campaign+status queries and fast recipient lookup.
    db[CAMPAIGN_RECIPIENTS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("campaign_id", ASCENDING), ("status", ASCENDING), ("row_number", ASCENDING)],
                name="idx_campaign_recipients_ws_camp_status_row",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("campaign_id", ASCENDING), ("validation_status", ASCENDING), ("row_number", ASCENDING)],
                name="idx_campaign_recipients_ws_camp_val_row",
            ),
            IndexModel(
                [("campaign_id", ASCENDING), ("normalized_email", ASCENDING)],
                name="idx_campaign_recipients_camp_email",
            ),
            IndexModel(
                [("campaign_id", ASCENDING), ("status", ASCENDING), ("next_retry_at", ASCENDING)],
                name="idx_campaign_recipients_camp_status_retry",
            ),
        ]
    )

    # Campaign deliveries: 1 durable delivery job per (campaign_id, recipient_id)
    _create_indexes_safe(
        db,
        CAMPAIGN_DELIVERIES_COLLECTION,
        [
            IndexModel(
                [("campaign_id", ASCENDING), ("recipient_id", ASCENDING)],
                unique=True,
                name="uq_campaign_deliveries_camp_recipient",
            ),
            IndexModel([("workspace_id", ASCENDING)], name="idx_campaign_deliveries_workspace"),
            IndexModel([("status", ASCENDING)], name="idx_campaign_deliveries_status"),
            IndexModel(
                [("campaign_id", ASCENDING), ("status", ASCENDING)],
                name="idx_campaign_deliveries_camp_status",
            ),
            IndexModel([("created_at", DESCENDING)], name="idx_campaign_deliveries_created"),
        ],
    )

    # Campaign jobs: worker queue claiming and workspace lookup.
    db[CAMPAIGN_JOBS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("status", ASCENDING), ("lease_expires_at", ASCENDING)],
                name="idx_campaign_jobs_status_lease",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("campaign_id", ASCENDING)],
                name="idx_campaign_jobs_workspace_campaign",
            ),
        ]
    )

    # Workspace-level email suppression list.
    db[EMAIL_SUPPRESSIONS_COLLECTION].create_indexes(
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("normalized_email", ASCENDING)],
                unique=True,
                name="uq_email_suppressions_workspace_email",
            ),
        ]
    )

    # Temporary parsed spreadsheet import batches (auto-expire after 24 hours).
    db[CAMPAIGN_IMPORTS_COLLECTION].create_indexes(
        [
            IndexModel([("expires_at", ASCENDING)], expireAfterSeconds=0, name="ttl_campaign_imports_expires"),
            IndexModel([("workspace_id", ASCENDING), ("created_at", DESCENDING)], name="idx_campaign_imports_ws_created"),
        ]
    )

    # AI Assistant conversation threads (workspace + user scoped).
    _create_indexes_safe(
        db,
        AI_CONVERSATIONS_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("owner_user_id", ASCENDING), ("updated_at", DESCENDING)],
                name="idx_ai_conversations_ws_user_updated",
            ),
        ],
    )

    # RAG collections: uploaded datasets, structured recipients, knowledge chunks, enrichment cache.
    _create_indexes_safe(
        db,
        UPLOADED_DATASETS_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("owner_user_id", ASCENDING), ("created_at", DESCENDING)],
                name="idx_uploaded_datasets_ws_user_created",
            ),
        ],
    )
    _create_indexes_safe(
        db,
        DATASET_RECIPIENTS_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING), ("row_number", ASCENDING)],
                name="idx_dataset_recipients_ws_ds_row",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING), ("validation_status", ASCENDING)],
                name="idx_dataset_recipients_ws_ds_val",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING), ("industry", ASCENDING)],
                name="idx_dataset_recipients_ws_ds_industry",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING), ("location", ASCENDING)],
                name="idx_dataset_recipients_ws_ds_location",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING), ("designation", ASCENDING)],
                name="idx_dataset_recipients_ws_ds_designation",
            ),
        ],
    )
    _create_indexes_safe(
        db,
        KNOWLEDGE_CHUNKS_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("document_id", ASCENDING), ("chunk_index", ASCENDING)],
                name="idx_knowledge_chunks_ws_doc_idx",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("source_type", ASCENDING)],
                name="idx_knowledge_chunks_ws_source",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("content_hash", ASCENDING)],
                name="idx_knowledge_chunks_ws_hash",
            ),
        ],
    )
    _create_indexes_safe(
        db,
        ENRICHMENT_RECORDS_COLLECTION,
        [
            IndexModel(
                [("workspace_id", ASCENDING), ("normalized_company", ASCENDING)],
                unique=True,
                name="uq_enrichment_records_ws_company",
            ),
            IndexModel(
                [("workspace_id", ASCENDING), ("dataset_id", ASCENDING)],
                name="idx_enrichment_records_ws_ds",
            ),
        ],
    )

    logger.info(
        "Verified MongoDB indexes for Phase 2–9 and Bulk Email Campaign collections."
    )
