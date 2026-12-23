"""Environment-driven application configuration."""

from functools import lru_cache
import os
from pathlib import Path
import secrets
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")

_EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(48)


def _parse_bool(value: str | None, default: bool) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _parse_int(value: str | None, default: int) -> int:
    if value is None:
        return default
    try:
        return int(value.strip())
    except ValueError:
        return default


class Settings(BaseModel):
    """Typed application settings loaded from environment variables."""

    app_name: str = "SmartMail AI"
    app_env: str = "development"
    app_debug: bool = True
    api_v1_prefix: str = "/api/v1"
    mongodb_url: str = "mongodb://localhost:27017"
    database_name: str = "smartmail_ai"
    frontend_url: str = "http://localhost:5173"
    backend_base_url: str = "http://localhost:8000"
    frontend_base_url: str = "http://localhost:5173"
    extra_cors_origins: str = ""
    mongodb_server_selection_timeout_ms: int = 5000

    # JWT & Token Lifetimes
    jwt_secret_key: str = _EPHEMERAL_DEV_SECRET
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 7
    refresh_token_remember_days: int = 30
    password_reset_expire_minutes: int = 30

    # Cookie Settings
    cookie_name: str = "smartmail_refresh_token"
    cookie_secure: bool = False
    cookie_samesite: Literal["lax", "strict", "none"] = "lax"

    # Rate Limiting
    rate_limit_enabled: bool = True
    login_max_attempts: int = 5
    auth_rate_limit_window_seconds: int = 300

    # Controlled Super Admin Bootstrap
    super_admin_email: str = ""
    super_admin_password: str = ""
    super_admin_full_name: str = "Platform Super Admin"

    # Transactional SMTP (Production)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from_email: str = "no-reply@smartmail.local"
    smtp_use_tls: bool = True

    # Phase 4: Google & Microsoft OAuth
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/v1/email-accounts/gmail/callback"

    microsoft_client_id: str = ""
    microsoft_client_secret: str = ""
    microsoft_tenant_id: str = "common"
    microsoft_redirect_uri: str = "http://localhost:8000/api/v1/email-accounts/outlook/callback"

    # Phase 4: AES-256-GCM Credential Encryption
    email_credential_encryption_key: str = ""
    email_credential_key_version: str = "v1"
    email_credential_previous_keys: str = ""
    oauth_state_expire_minutes: int = 10

    # Phase 5: Cloudinary & Document Storage
    cloudinary_cloud_name: str = "sw5xd9qk"
    cloudinary_api_key: str = "396376183427136"
    cloudinary_api_secret: str = ""
    max_file_size_mb: int = 25
    max_files_per_upload: int = 10
    document_url_expiry_seconds: int = 300

    @property
    def max_file_size_bytes(self) -> int:
        """Maximum allowed individual upload size in bytes."""
        return max(1, self.max_file_size_mb) * 1024 * 1024

    @property
    def is_cloudinary_configured(self) -> bool:
        """Return True when Cloudinary cloud name, API key, and API secret are all set."""
        return bool(
            self.cloudinary_cloud_name.strip()
            and self.cloudinary_api_key.strip()
            and self.cloudinary_api_secret.strip()
        )

    @property
    def cors_origins(self) -> list[str]:
        """Return allowed CORS origins without duplicates."""
        origins: list[str] = []
        for candidate in (
            self.frontend_url,
            self.frontend_base_url,
            self.backend_base_url,
            *(item.strip() for item in self.extra_cors_origins.split(",") if item.strip()),
        ):
            normalized = candidate.rstrip("/")
            if normalized and normalized not in origins:
                origins.append(normalized)
        if self.app_env == "development":
            for local_origin in (
                "http://localhost:5173",
                "http://127.0.0.1:5173",
                "http://localhost:4173",
                "http://127.0.0.1:4173",
            ):
                if local_origin not in origins:
                    origins.append(local_origin)
        return origins

    @property
    def is_production(self) -> bool:
        """Return True when running in production environment."""
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    app_env = os.getenv("APP_ENV", "development")
    jwt_secret = os.getenv("JWT_SECRET_KEY", "").strip()
    if not jwt_secret:
        if app_env.lower() == "production":
            raise RuntimeError("JWT_SECRET_KEY must be configured in production.")
        jwt_secret = _EPHEMERAL_DEV_SECRET

    samesite_raw = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()
    samesite: Literal["lax", "strict", "none"] = (
        samesite_raw if samesite_raw in {"lax", "strict", "none"} else "lax"
    )

    render_external_url = os.getenv("RENDER_EXTERNAL_URL", "").strip().rstrip("/")
    default_frontend_url = render_external_url or "http://localhost:5173"
    default_backend_url = render_external_url or "http://localhost:8000"

    frontend_url = os.getenv("FRONTEND_URL", "").strip() or default_frontend_url
    backend_base_url = (
        os.getenv("BACKEND_BASE_URL", "").strip() or default_backend_url
    ).rstrip("/")
    frontend_base_url = (
        os.getenv("FRONTEND_BASE_URL", "").strip() or frontend_url
    ).rstrip("/")
    api_prefix = os.getenv("API_V1_PREFIX", "/api/v1").strip()

    return Settings(
        app_name=os.getenv("APP_NAME", "SmartMail AI"),
        app_env=app_env,
        app_debug=_parse_bool(
            os.getenv("APP_DEBUG"), app_env.lower() != "production"
        ),
        api_v1_prefix=api_prefix,
        mongodb_url=(
            os.getenv("MONGODB_URL", "").strip()
            or os.getenv("MONGODB_URI", "").strip()
            or "mongodb://localhost:27017"
        ),
        database_name=os.getenv("DATABASE_NAME", "smartmail_ai"),
        frontend_url=frontend_url,
        backend_base_url=backend_base_url,
        frontend_base_url=frontend_base_url,
        extra_cors_origins=os.getenv("CORS_ORIGINS", "").strip(),
        jwt_secret_key=jwt_secret,
        jwt_algorithm=os.getenv("JWT_ALGORITHM", "HS256"),
        access_token_expire_minutes=_parse_int(
            os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES"), 15
        ),
        refresh_token_expire_days=_parse_int(
            os.getenv("REFRESH_TOKEN_EXPIRE_DAYS"), 7
        ),
        refresh_token_remember_days=_parse_int(
            os.getenv("REFRESH_TOKEN_REMEMBER_DAYS"), 30
        ),
        password_reset_expire_minutes=_parse_int(
            os.getenv("PASSWORD_RESET_EXPIRE_MINUTES"), 30
        ),
        cookie_name=os.getenv("COOKIE_NAME", "smartmail_refresh_token"),
        cookie_secure=_parse_bool(
            os.getenv("COOKIE_SECURE"), app_env.lower() == "production"
        ),
        cookie_samesite=samesite,
        rate_limit_enabled=_parse_bool(os.getenv("RATE_LIMIT_ENABLED"), True),
        login_max_attempts=_parse_int(os.getenv("LOGIN_MAX_ATTEMPTS"), 5),
        auth_rate_limit_window_seconds=_parse_int(
            os.getenv("AUTH_RATE_LIMIT_WINDOW_SECONDS"), 300
        ),
        super_admin_email=os.getenv("SUPER_ADMIN_EMAIL", "").strip(),
        super_admin_password=os.getenv("SUPER_ADMIN_PASSWORD", ""),
        super_admin_full_name=os.getenv(
            "SUPER_ADMIN_FULL_NAME", "Platform Super Admin"
        ).strip(),
        smtp_host=os.getenv("SMTP_HOST", "").strip(),
        smtp_port=_parse_int(os.getenv("SMTP_PORT"), 587),
        smtp_username=os.getenv("SMTP_USERNAME", "").strip(),
        smtp_password=os.getenv("SMTP_PASSWORD", ""),
        smtp_from_email=os.getenv("SMTP_FROM_EMAIL", "no-reply@smartmail.local"),
        smtp_use_tls=_parse_bool(os.getenv("SMTP_USE_TLS"), True),
        google_client_id=os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        google_client_secret=os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        google_redirect_uri=os.getenv(
            "GOOGLE_REDIRECT_URI",
            f"{backend_base_url}{api_prefix}/email-accounts/gmail/callback",
        ).strip(),
        microsoft_client_id=os.getenv("MICROSOFT_CLIENT_ID", "").strip(),
        microsoft_client_secret=os.getenv("MICROSOFT_CLIENT_SECRET", "").strip(),
        microsoft_tenant_id=os.getenv("MICROSOFT_TENANT_ID", "common").strip() or "common",
        microsoft_redirect_uri=os.getenv(
            "MICROSOFT_REDIRECT_URI",
            f"{backend_base_url}{api_prefix}/email-accounts/outlook/callback",
        ).strip(),
        email_credential_encryption_key=os.getenv(
            "EMAIL_CREDENTIAL_ENCRYPTION_KEY", ""
        ).strip(),
        email_credential_key_version=os.getenv(
            "EMAIL_CREDENTIAL_KEY_VERSION", "v1"
        ).strip() or "v1",
        email_credential_previous_keys=os.getenv(
            "EMAIL_CREDENTIAL_PREVIOUS_KEYS", ""
        ).strip(),
        oauth_state_expire_minutes=_parse_int(
            os.getenv("OAUTH_STATE_EXPIRE_MINUTES"), 10
        ),
        **_load_cloudinary_settings(),
    )


def _load_cloudinary_settings() -> dict[str, object]:
    """Resolve Cloudinary settings from individual env vars or optional CLOUDINARY_URL."""
    cloud_name = os.getenv("CLOUDINARY_CLOUD_NAME", "").strip()
    api_key = os.getenv("CLOUDINARY_API_KEY", "").strip()
    api_secret = os.getenv("CLOUDINARY_API_SECRET", "").strip()
    cloudinary_url = os.getenv("CLOUDINARY_URL", "").strip()

    if cloudinary_url and cloudinary_url.startswith("cloudinary://"):
        without_scheme = cloudinary_url[len("cloudinary://") :]
        if "@" in without_scheme:
            creds, parsed_cloud = without_scheme.rsplit("@", 1)
            if ":" in creds:
                parsed_key, parsed_secret = creds.split(":", 1)
                cloud_name = cloud_name or parsed_cloud.strip()
                api_key = api_key or parsed_key.strip()
                api_secret = api_secret or parsed_secret.strip()

    return {
        "cloudinary_cloud_name": cloud_name or "sw5xd9qk",
        "cloudinary_api_key": api_key or "396376183427136",
        "cloudinary_api_secret": api_secret,
        "max_file_size_mb": max(1, _parse_int(os.getenv("MAX_FILE_SIZE_MB"), 25)),
        "max_files_per_upload": max(
            1, _parse_int(os.getenv("MAX_FILES_PER_UPLOAD"), 10)
        ),
        "document_url_expiry_seconds": max(
            30, _parse_int(os.getenv("DOCUMENT_URL_EXPIRY_SECONDS"), 300)
        ),
    }
