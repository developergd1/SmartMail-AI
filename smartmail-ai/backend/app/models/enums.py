"""Domain status, account-type, and email provider enumerations."""

from enum import StrEnum


class AccountType(StrEnum):
    """Two global SmartMail AI account categories."""

    SUPER_ADMIN = "super_admin"
    USER = "user"


class AccountStatus(StrEnum):
    """Lifecycle status for user accounts and workspaces."""

    ACTIVE = "active"
    SUSPENDED = "suspended"


class ApprovalStatus(StrEnum):
    """Admin approval lifecycle state for normal user accounts."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class EmailProvider(StrEnum):
    """Supported outgoing/connected email providers."""

    GMAIL = "gmail"
    OUTLOOK = "outlook"
    SMTP = "smtp"


class EmailAccountStatus(StrEnum):
    """Connection lifecycle states for connected email accounts."""

    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    EXPIRED = "expired"
    RECONNECT_REQUIRED = "reconnect_required"
    CONNECTION_FAILED = "connection_failed"


class SmtpEncryptionType(StrEnum):
    """Supported SMTP transport encryption modes."""

    SSL_TLS = "ssl_tls"
    STARTTLS = "starttls"


class CloudinaryResourceType(StrEnum):
    """Cloudinary asset resource types used by Phase 5 documents."""

    IMAGE = "image"
    RAW = "raw"


class CloudinaryDeliveryType(StrEnum):
    """Cloudinary delivery access type enforced for workspace documents."""

    AUTHENTICATED = "authenticated"


class DocumentStatus(StrEnum):
    """Lifecycle states for uploaded workspace documents."""

    PENDING_UPLOAD = "pending_upload"
    UPLOADING = "uploading"
    AVAILABLE = "available"
    FAILED = "failed"
    REJECTED = "rejected"
    DELETION_PENDING = "deletion_pending"
    DELETED = "deleted"


class DocumentUploadStatus(StrEnum):
    """Upload pipeline state tracked on document metadata."""

    INITIATED = "initiated"
    UPLOADING = "uploading"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class EmailBodyType(StrEnum):
    """Supported email body formats for outgoing messages."""

    HTML = "html"
    TEXT = "text"


class EmailSendStatus(StrEnum):
    """Provider submission and draft lifecycle states for email history."""

    DRAFT = "draft"
    QUEUED = "queued"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"


class DeliveryStatus(StrEnum):
    """Honest provider delivery tracking states."""

    UNKNOWN = "unknown"
    ACCEPTED = "accepted"
    DELIVERED = "delivered"
    BOUNCED = "bounced"
    FAILED = "failed"


class CampaignStatus(StrEnum):
    """Lifecycle states for bulk email campaigns."""

    DRAFT = "draft"
    VALIDATED = "validated"
    SCHEDULED = "scheduled"
    QUEUED = "queued"
    SENDING = "sending"
    PAUSED = "paused"
    COMPLETED = "completed"
    COMPLETED_WITH_ERRORS = "completed_with_errors"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CampaignType(StrEnum):
    """Campaign classification separating marketing and transactional workflows."""

    MARKETING = "marketing"
    TRANSACTIONAL = "transactional"


class CampaignSendingMode(StrEnum):
    """Dispatch mode for bulk campaigns: separate 1-to-1 emails or BCC batches."""

    INDIVIDUAL = "individual"
    BCC_BULK = "bcc_bulk"


class CampaignRecipientValidationStatus(StrEnum):
    """Pre-send validation state of an imported campaign recipient."""

    VALID = "valid"
    INVALID = "invalid"
    DUPLICATE = "duplicate"
    MISSING_EMAIL = "missing_email"
    SUPPRESSED = "suppressed"


class CampaignRecipientStatus(StrEnum):
    """Execution lifecycle states for each campaign recipient."""

    PENDING = "pending"
    QUEUED = "queued"
    PROCESSING = "processing"
    SENDING = "sending"
    SENT = "sent"
    FAILED = "failed"
    BOUNCED = "bounced"
    SKIPPED = "skipped"
    SUPPRESSED = "suppressed"


class CampaignJobStatus(StrEnum):
    """Durable background job status for campaign batch execution."""

    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class CampaignErrorCategory(StrEnum):
    """Standardized failure classification for retry vs permanent failure decisions."""

    AUTH_ERROR = "auth_error"
    TOKEN_EXPIRED = "token_expired"
    PROVIDER_RATE_LIMIT = "provider_rate_limit"
    INVALID_RECIPIENT = "invalid_recipient"
    ATTACHMENT_ERROR = "attachment_error"
    NETWORK_ERROR = "network_error"
    PROVIDER_UNAVAILABLE = "provider_unavailable"
    PERMISSION_ERROR = "permission_error"
    UNKNOWN_ERROR = "unknown_error"


class SuppressionReason(StrEnum):
    """Reasons an email address is suppressed from workspace bulk campaigns."""

    UNSUBSCRIBED = "unsubscribed"
    BOUNCED = "bounced"
    COMPLAINT = "complaint"
    OPTED_OUT = "opted_out"
    MANUAL = "manual"
