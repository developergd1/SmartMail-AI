"""Structured audit logging for security-sensitive authentication and workspace events."""

import logging

audit_logger = logging.getLogger("smartmail_ai.audit")


def log_security_event(
    event: str,
    *,
    workspace_id: str | None = None,
    actor_user_id: str | None = None,
    target_id: str | None = None,
    ip: str | None = None,
    outcome: str = "success",
    detail: str | None = None,
) -> None:
    """Log a non-sensitive security audit trail entry."""
    audit_logger.info(
        "AUDIT | event=%s | outcome=%s | workspace_id=%s | actor=%s | target=%s | ip=%s | detail=%s",
        event,
        outcome,
        workspace_id or "-",
        actor_user_id or "-",
        target_id or "-",
        ip or "-",
        detail or "-",
    )
