"""Recipient validation, header-injection defense, and HTML sanitization for Phase 7."""

from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from html import escape, unescape
from html.parser import HTMLParser
import re
from typing import TYPE_CHECKING

from email_validator import EmailNotValidError, validate_email
from fastapi import status

from app.core.config import get_settings
from app.models.enums import EmailBodyType
from app.schemas.email_sending import EmailSendRequest, EmailSendingError

if TYPE_CHECKING:
    from app.services.attachment_service import ResolvedAttachment

_CONTROL_CHAR_RE = re.compile(r"[\r\n\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
_TAG_STRIP_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")

_FORBIDDEN_CONTAINER_TAGS = {
    "script",
    "style",
    "iframe",
    "frame",
    "frameset",
    "object",
    "embed",
    "applet",
    "form",
    "input",
    "button",
    "textarea",
    "select",
    "svg",
    "math",
    "base",
    "meta",
    "link",
}

_ALLOWED_HTML_TAGS = {
    "a",
    "b",
    "blockquote",
    "br",
    "code",
    "div",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "i",
    "li",
    "ol",
    "p",
    "pre",
    "span",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "u",
    "ul",
}

_VOID_TAGS = {"br", "hr"}

_ALLOWED_ATTRIBUTES: dict[str, set[str]] = {
    "a": {"href", "title", "target", "rel"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan"},
}

_SAFE_URI_SCHEMES = ("http://", "https://", "mailto:")


def _is_safe_href(raw_url: str) -> bool:
    normalized = unescape(raw_url).strip().lower()
    normalized = re.sub(r"[\x00-\x20]+", "", normalized)
    return normalized.startswith(_SAFE_URI_SCHEMES)


class _SafeEmailHtmlSanitizer(HTMLParser):
    """Allowlist HTML sanitizer stripping scripts, event handlers, and unsafe URIs."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self._chunks: list[str] = []
        self._skip_depth: int = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _FORBIDDEN_CONTAINER_TAGS:
            self._skip_depth += 1
            return
        if self._skip_depth > 0 or lower not in _ALLOWED_HTML_TAGS:
            return

        allowed_attrs = _ALLOWED_ATTRIBUTES.get(lower, set())
        safe_attrs: list[str] = []
        for attr_name, attr_val in attrs:
            key = attr_name.lower()
            if key.startswith("on") or key not in allowed_attrs or attr_val is None:
                continue
            if lower == "a" and key == "href" and not _is_safe_href(attr_val):
                continue
            safe_attrs.append(f'{key}="{escape(attr_val, quote=True)}"')

        if lower == "a":
            if not any(item.startswith("rel=") for item in safe_attrs):
                safe_attrs.append('rel="noopener noreferrer"')

        attr_str = f" {' '.join(safe_attrs)}" if safe_attrs else ""
        self._chunks.append(f"<{lower}{attr_str}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in _FORBIDDEN_CONTAINER_TAGS or self._skip_depth > 0:
            return
        if lower in _VOID_TAGS:
            self._chunks.append(f"<{lower}>")

    def handle_endtag(self, tag: str) -> None:
        lower = tag.lower()
        if lower in _FORBIDDEN_CONTAINER_TAGS:
            if self._skip_depth > 0:
                self._skip_depth -= 1
            return
        if self._skip_depth > 0 or lower not in _ALLOWED_HTML_TAGS or lower in _VOID_TAGS:
            return
        self._chunks.append(f"</{lower}>")

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(escape(data, quote=False))

    def handle_entityref(self, name: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(f"&{name};")

    def handle_charref(self, name: str) -> None:
        if self._skip_depth == 0:
            self._chunks.append(f"&#{name};")

    def get_sanitized_html(self) -> str:
        return "".join(self._chunks).strip()


def sanitize_html_content(raw_html: str) -> str:
    """Strip unsafe tags, attributes, event handlers, and scriptable URIs from email HTML."""
    sanitizer = _SafeEmailHtmlSanitizer()
    sanitizer.feed(raw_html)
    sanitizer.close()
    return sanitizer.get_sanitized_html()


def html_to_plain_text(html_content: str) -> str:
    """Derive clean plain-text content from HTML for multipart emails and previews."""
    with_breaks = re.sub(r"</?(?:p|div|br|li|tr|h[1-6])\b[^>]*>", "\n", html_content, flags=re.IGNORECASE)
    stripped = _TAG_STRIP_RE.sub("", with_breaks)
    decoded = unescape(stripped)
    lines = [line.strip() for line in decoded.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def build_body_preview(text: str, *, max_length: int = 240) -> str:
    """Build a short single-line summary for history records without storing full HTML."""
    collapsed = _WHITESPACE_RE.sub(" ", text).strip()
    if len(collapsed) <= max_length:
        return collapsed
    return f"{collapsed[: max_length - 3].rstrip()}..."


def assert_no_header_injection(value: str, field_name: str) -> str:
    """Reject CR/LF/NUL and control characters to block SMTP/MIME header injection."""
    if _CONTROL_CHAR_RE.search(value):
        raise EmailSendingError(
            f"{field_name} contains disallowed control or newline characters.",
            status_code=status.HTTP_400_BAD_REQUEST,
            error_code="HEADER_INJECTION_DETECTED",
        )
    return value.strip()


@dataclass
class ValidatedEmailPayload:
    """Normalized, sanitized email payload ready for provider dispatch."""

    to: list[str]
    cc: list[str]
    bcc: list[str]
    subject: str
    body_type: EmailBodyType
    html_body: str | None
    text_body: str
    body_preview: str
    unsubscribe_url: str | None = None

    @property
    def total_recipients(self) -> int:
        return len(self.to) + len(self.cc) + len(self.bcc)


class EmailValidationService:
    """Validates recipients, prevents header injection, and sanitizes email content."""

    @staticmethod
    def _validate_address_list(
        addresses: list[str],
        *,
        field_name: str,
        already_seen: set[str],
    ) -> list[str]:
        normalized: list[str] = []
        for raw in addresses:
            cleaned = assert_no_header_injection(raw, field_name)
            if not cleaned:
                continue
            try:
                result = validate_email(cleaned, check_deliverability=False)
            except EmailNotValidError as exc:
                raise EmailSendingError(
                    f"Invalid email address in {field_name}: '{cleaned}'.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="INVALID_RECIPIENT",
                ) from exc

            canonical = result.normalized.lower()
            if canonical not in already_seen:
                already_seen.add(canonical)
                normalized.append(canonical)
        return normalized

    def validate_and_prepare(
        self,
        payload: EmailSendRequest,
        *,
        max_recipients: int | None = None,
    ) -> ValidatedEmailPayload:
        """Validate recipients, subject, body, and produce sanitized content."""
        settings = get_settings()
        recipient_limit = (
            settings.email_max_recipients if max_recipients is None else max_recipients
        )
        seen: set[str] = set()

        # Deduplicate preserving To -> CC -> BCC priority so BCC addresses never leak into To/CC.
        to_list = self._validate_address_list(payload.to, field_name="to", already_seen=seen)
        cc_list = self._validate_address_list(payload.cc, field_name="cc", already_seen=seen)
        bcc_list = self._validate_address_list(payload.bcc, field_name="bcc", already_seen=seen)

        total_recipients = len(to_list) + len(cc_list) + len(bcc_list)
        if total_recipients == 0:
            raise EmailSendingError(
                "At least one valid recipient (To, CC, or BCC) is required.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="RECIPIENT_REQUIRED",
            )
        if total_recipients > recipient_limit:
            raise EmailSendingError(
                f"Total recipients cannot exceed {recipient_limit} per email.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="TOO_MANY_RECIPIENTS",
            )

        subject = assert_no_header_injection(payload.subject, "subject")
        if not subject:
            raise EmailSendingError(
                "Email subject cannot be empty.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="MISSING_SUBJECT",
            )

        if payload.body_type == EmailBodyType.HTML:
            sanitized_html = sanitize_html_content(payload.body)
            plain_text = html_to_plain_text(sanitized_html)
            if not sanitized_html or not plain_text:
                raise EmailSendingError(
                    "Email body does not contain any safe renderable content.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                    error_code="EMPTY_BODY",
                )
            preview = build_body_preview(plain_text)
            return ValidatedEmailPayload(
                to=to_list,
                cc=cc_list,
                bcc=bcc_list,
                subject=subject,
                body_type=EmailBodyType.HTML,
                html_body=sanitized_html,
                text_body=plain_text,
                body_preview=preview,
            )

        plain_text = payload.body.replace("\x00", "").strip()
        if not plain_text:
            raise EmailSendingError(
                "Email body cannot be empty.",
                status_code=status.HTTP_400_BAD_REQUEST,
                error_code="EMPTY_BODY",
            )
        return ValidatedEmailPayload(
            to=to_list,
            cc=cc_list,
            bcc=bcc_list,
            subject=subject,
            body_type=EmailBodyType.TEXT,
            html_body=None,
            text_body=plain_text,
            body_preview=build_body_preview(plain_text),
        )


def build_mime_message(
    *,
    sender_email: str,
    sender_name: str | None,
    payload: ValidatedEmailPayload,
    attachments: list["ResolvedAttachment"],
    include_bcc_header: bool = False,
) -> EmailMessage:
    """Build a sanitized RFC 2822 EmailMessage with multipart text/html and attachments."""
    msg = EmailMessage()
    clean_sender = assert_no_header_injection(sender_email, "sender_email")
    clean_name = assert_no_header_injection(sender_name, "sender_name") if sender_name else ""
    msg["From"] = formataddr((clean_name, clean_sender)) if clean_name else clean_sender
    if payload.to:
        msg["To"] = ", ".join(payload.to)
    if payload.cc:
        msg["Cc"] = ", ".join(payload.cc)
    if include_bcc_header and payload.bcc:
        msg["Bcc"] = ", ".join(payload.bcc)
    msg["Subject"] = payload.subject
    msg["Message-ID"] = make_msgid(domain=clean_sender.split("@", 1)[-1] if "@" in clean_sender else None)
    if payload.unsubscribe_url:
        safe_unsub = assert_no_header_injection(payload.unsubscribe_url, "unsubscribe_url")
        msg["List-Unsubscribe"] = f"<{safe_unsub}>"
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

    msg.set_content(payload.text_body, subtype="plain", charset="utf-8")
    if payload.body_type == EmailBodyType.HTML and payload.html_body:
        msg.add_alternative(payload.html_body, subtype="html", charset="utf-8")

    for attachment in attachments:
        maintype, _, subtype = attachment.mime_type.partition("/")
        if not maintype or not subtype:
            maintype, subtype = "application", "octet-stream"
        msg.add_attachment(
            attachment.content,
            maintype=maintype,
            subtype=subtype,
            filename=attachment.filename,
        )
    return msg
