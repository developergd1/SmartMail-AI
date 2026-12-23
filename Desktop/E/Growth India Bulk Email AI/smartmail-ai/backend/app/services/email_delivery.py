"""Transactional email delivery abstraction for password recovery."""

from email.message import EmailMessage
import smtplib
from typing import Protocol

from app.core.config import get_settings
from app.core.logging import logger


class EmailDeliveryProvider(Protocol):
    """Contract for dispatching transactional authentication emails."""

    def send_password_reset(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_link: str,
    ) -> None:
        """Deliver password reset instructions."""


class DevelopmentEmailDelivery:
    """Safe development delivery handler that avoids logging raw reset tokens."""

    def __init__(self) -> None:
        self.last_dispatched: dict[str, str] = {}

    def send_password_reset(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_link: str,
    ) -> None:
        self.last_dispatched[f"reset:{recipient_email}"] = reset_link
        logger.info("Prepared development password reset delivery.")


class SmtpEmailDelivery:
    """Production SMTP transactional delivery provider."""

    def send_password_reset(
        self,
        *,
        recipient_email: str,
        full_name: str,
        reset_link: str,
    ) -> None:
        settings = get_settings()
        if not settings.smtp_host:
            raise RuntimeError("SMTP_HOST must be configured for production email delivery.")

        message = EmailMessage()
        message["From"] = settings.smtp_from_email
        message["To"] = recipient_email
        message["Subject"] = "Reset your SmartMail AI password"
        message.set_content(
            f"Hello {full_name},\n\n"
            "We received a request to reset your SmartMail AI password.\n"
            f"Reset your password using the link below:\n{reset_link}\n\n"
            "If you did not request a password reset, you can safely ignore this message."
        )

        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            if settings.smtp_use_tls:
                smtp.starttls()
            if settings.smtp_username and settings.smtp_password:
                smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(message)


_dev_delivery = DevelopmentEmailDelivery()
_smtp_delivery = SmtpEmailDelivery()


def get_email_delivery_provider() -> EmailDeliveryProvider:
    """Return configured transactional email delivery provider based on environment."""
    settings = get_settings()
    if settings.is_production or settings.smtp_host:
        return _smtp_delivery
    return _dev_delivery


def get_dev_delivery_outbox() -> DevelopmentEmailDelivery:
    """Return the development delivery provider (useful in local/automated tests)."""
    return _dev_delivery
