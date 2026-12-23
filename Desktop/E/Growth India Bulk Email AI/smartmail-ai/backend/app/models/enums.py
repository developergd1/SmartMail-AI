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
