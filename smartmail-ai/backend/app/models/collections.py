"""MongoDB collection name constants."""

USERS_COLLECTION = "users"
WORKSPACES_COLLECTION = "workspaces"
REFRESH_SESSIONS_COLLECTION = "refresh_sessions"
PASSWORD_RESETS_COLLECTION = "password_resets"

# Phase 3, 4 & 5 workspace-scoped collections
EMAIL_ACCOUNTS_COLLECTION = "email_accounts"
ACTIVITY_LOGS_COLLECTION = "activity_logs"
USER_ACTIVITY_EVENTS_COLLECTION = "user_activity_events"
OAUTH_STATES_COLLECTION = "oauth_states"
DOCUMENTS_COLLECTION = "documents"

# Phase 7 email sending history collection
EMAIL_HISTORY_COLLECTION = "email_history"
BULK_EMAIL_JOBS_COLLECTION = "bulk_email_jobs"

# Phase 6 AI Assistant conversations collection
AI_CONVERSATIONS_COLLECTION = "ai_conversations"

# Bulk Email Campaign Manager collections
EMAIL_CAMPAIGNS_COLLECTION = "email_campaigns"
CAMPAIGN_RECIPIENTS_COLLECTION = "campaign_recipients"
CAMPAIGN_DELIVERIES_COLLECTION = "campaign_deliveries"
CAMPAIGN_JOBS_COLLECTION = "campaign_jobs"
EMAIL_SUPPRESSIONS_COLLECTION = "email_suppressions"
CAMPAIGN_IMPORTS_COLLECTION = "campaign_imports"

# RAG-powered intelligent email automation collections
UPLOADED_DATASETS_COLLECTION = "uploaded_datasets"
DATASET_RECIPIENTS_COLLECTION = "dataset_recipients"
KNOWLEDGE_CHUNKS_COLLECTION = "knowledge_chunks"
ENRICHMENT_RECORDS_COLLECTION = "enrichment_records"
