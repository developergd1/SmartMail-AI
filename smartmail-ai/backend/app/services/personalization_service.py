"""Secure template personalization and HMAC-signed unsubscribe token service."""

import base64
from dataclasses import dataclass
import hashlib
import hmac
from html import escape
import json
import re
from typing import Any

from app.core.config import get_settings
from app.models.enums import EmailBodyType
from app.services.email_validation_service import sanitize_html_content

# Matches {{key}} and {{key | default: "fallback"}} or {{key | default: 'fallback'}}
_PLACEHOLDER_RE = re.compile(
    r"\{\{\s*([a-zA-Z0-9_]+)(?:\s*\|\s*default\s*:\s*(?:\"([^\"]*)\"|'([^']*)'))?\s*\}\}"
)
_CONTROL_RE = re.compile(r"[\r\n\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


@dataclass
class RenderedCampaignEmail:
    """Rendered subject/body plus placeholder diagnostic warnings for one recipient."""

    subject: str
    body: str
    unresolved_placeholders: list[str]
    missing_fields: list[str]


def _unsubscribe_secret() -> bytes:
    return hashlib.sha256(
        f"smartmail:unsubscribe:{get_settings().jwt_secret_key}".encode("utf-8")
    ).digest()


def create_unsubscribe_token(*, workspace_id: str, email: str, campaign_id: str) -> str:
    """Create tamper-resistant signed token encoding workspace, campaign, and email."""
    payload = json.dumps(
        {
            "ws": workspace_id,
            "em": email.strip().lower(),
            "cid": campaign_id,
        },
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")
    sig = hmac.new(_unsubscribe_secret(), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def verify_unsubscribe_token(token: str) -> dict[str, str] | None:
    """Verify HMAC signature and return `{ws, em, cid}` or None if invalid."""
    if not token or "." not in token:
        return None
    b64_payload, provided_sig = token.rsplit(".", 1)
    expected_sig = hmac.new(
        _unsubscribe_secret(), b64_payload.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        return None
    padded = b64_payload + "=" * ((4 - len(b64_payload) % 4) % 4)
    try:
        raw = base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            return None
        ws = str(data.get("ws") or "").strip()
        em = str(data.get("em") or "").strip().lower()
        cid = str(data.get("cid") or "").strip()
        if not ws or not em:
            return None
        return {"ws": ws, "em": em, "cid": cid}
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError):
        return None


def build_unsubscribe_url(token: str) -> str:
    settings = get_settings()
    base = (settings.backend_base_url or "http://localhost:8000").rstrip("/")
    prefix = settings.api_v1_prefix.rstrip("/")
    return f"{base}{prefix}/campaigns/unsubscribe?token={token}"


def extract_template_placeholders(text: str) -> list[str]:
    """Return unique lowercase placeholder keys referenced in a template string."""
    keys: list[str] = []
    for match in _PLACEHOLDER_RE.finditer(text or ""):
        key = match.group(1).lower()
        if key not in keys:
            keys.append(key)
    return keys


def find_unresolved_placeholders(
    *,
    subject_template: str,
    body_template: str,
    available_placeholders: list[str],
) -> list[str]:
    """Identify placeholders referenced in templates that do not match known columns."""
    known = {p.lower() for p in available_placeholders} | {"name", "email", "company", "designation", "unsubscribe_url"}
    referenced = extract_template_placeholders(f"{subject_template}\n{body_template}")
    return [key for key in referenced if key not in known]


def render_template_for_recipient(
    *,
    subject_template: str,
    body_template: str,
    body_format: EmailBodyType,
    recipient_data: dict[str, Any],
    available_placeholders: list[str] | None = None,
    unsubscribe_url: str | None = None,
    append_unsubscribe_footer: bool = False,
) -> RenderedCampaignEmail:
    """Render personalized subject and body with strict HTML escaping and header sanitization."""
    normalized_data: dict[str, str] = {}
    for k, v in (recipient_data or {}).items():
        clean_k = str(k).strip().lower()
        normalized_data[clean_k] = "" if v is None else _CONTROL_RE.sub(" ", str(v)).strip()
    if unsubscribe_url:
        normalized_data["unsubscribe_url"] = unsubscribe_url

    known_set = {p.lower() for p in (available_placeholders or [])} | set(normalized_data.keys()) | {
        "name",
        "email",
        "company",
        "designation",
        "unsubscribe_url",
    }

    unresolved: list[str] = []
    missing_fields: list[str] = []

    def _replace(match: re.Match[str], *, for_html: bool) -> str:
        key = match.group(1).lower()
        fallback = match.group(2) if match.group(2) is not None else match.group(3)
        raw_val = normalized_data.get(key, "")
        if not raw_val:
            if fallback is not None:
                raw_val = fallback
            else:
                if key not in known_set and key not in unresolved:
                    unresolved.append(key)
                elif key not in missing_fields:
                    missing_fields.append(key)
        if for_html:
            return escape(raw_val, quote=True)
        return _CONTROL_RE.sub(" ", raw_val)

    rendered_subject = _PLACEHOLDER_RE.sub(lambda m: _replace(m, for_html=False), subject_template or "")
    rendered_subject = _CONTROL_RE.sub(" ", rendered_subject).strip()

    is_html = body_format == EmailBodyType.HTML
    rendered_body = _PLACEHOLDER_RE.sub(lambda m: _replace(m, for_html=is_html), body_template or "")

    has_custom_unsub = "unsubscribe_url" in extract_template_placeholders(body_template or "")
    if append_unsubscribe_footer and unsubscribe_url and not has_custom_unsub:
        if is_html:
            safe_url = escape(unsubscribe_url, quote=True)
            footer = (
                '<hr style="border:none;border-top:1px solid #e4e4e7;margin:20px 0;">'
                '<p style="font-size:12px;color:#71717a;">'
                f'If you prefer not to receive these emails, you may <a href="{safe_url}" rel="noopener noreferrer">unsubscribe here</a>.'
                "</p>"
            )
            rendered_body = f"{rendered_body}\n{footer}"
        else:
            rendered_body = f"{rendered_body}\n\n---\nUnsubscribe: {unsubscribe_url}"

    if is_html:
        rendered_body = sanitize_html_content(rendered_body)

    return RenderedCampaignEmail(
        subject=rendered_subject,
        body=rendered_body,
        unresolved_placeholders=unresolved,
        missing_fields=missing_fields,
    )
