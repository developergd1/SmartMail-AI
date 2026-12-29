"""AI Email Generation service with HTML/text formatting and email-only scope enforcement."""

from html import escape
import re
from typing import Any, Iterator

from fastapi import HTTPException, status
from langchain_core.messages import HumanMessage, SystemMessage

from app.core.config import get_settings
from app.models.enums import EmailBodyType
from app.prompts import EMAIL_GENERATION_PROMPT, get_system_prompt
from app.schemas.ai_assistant import (
    AiEmailDraftData,
    AiGenerateApiRequest,
    EmailTone,
    normalize_language,
    normalize_tone,
)
from app.services.email_validation_service import (
    html_to_plain_text,
    sanitize_html_content,
)
from app.services.gemini_service import GeminiService, GeminiServiceError, parse_json_object
from app.services.prompt_service import PromptService, sanitize_untrusted_text

_HTML_TAG_RE = re.compile(
    r"<(?:p|div|br|ul|ol|li|h[1-6]|strong|b|em|i|u|a|table|blockquote|hr)\b",
    re.IGNORECASE,
)
_CONTROL_CHAR_RE = re.compile(r"[\r\n\x00-\x1f\x7f]+")
_SUBJECT_LINE_RE = re.compile(
    r"^\s*(?:#{1,3}\s*)?(?:\*{1,2})?subject\s*:\s*(?:\*{1,2})?(.+?)(?:\*{1,2})?\s*$",
    re.IGNORECASE,
)

_EMAIL_ONLY_DIRECTIVE = (
    "\n\nStrict Operational Rules:\n"
    "- You are ONLY capable of generating emails. Do NOT answer general coding, math, trivia, "
    "or non-email requests. If the user's request cannot reasonably be fulfilled as an email, "
    'respond ONLY with JSON: {"refused": true, "reason": "SmartMail AI Assistant only generates and refines emails."}.\n'
)

_HTML_FORMAT_DIRECTIVE = (
    "- Format the \"body\" value as clean, well-structured semantic HTML suitable for email clients "
    "(use <p>, <br>, <strong>, <em>, <ul>, <ol>, <li>, <a> tags only; do NOT include <html>, <head>, "
    "<style>, or <script> tags).\n"
)

_TEXT_FORMAT_DIRECTIVE = (
    "- Format the \"body\" value as clean plain text with natural paragraph breaks and no HTML tags.\n"
)


def normalize_email_subject(raw_subject: str | None, fallback: str = "Generated Email") -> str:
    """Strip control characters and clamp subject to configured maximum length."""
    cleaned = _CONTROL_CHAR_RE.sub(" ", str(raw_subject or "")).strip()
    cleaned = re.sub(r"\s{2,}", " ", cleaned)
    if not cleaned:
        cleaned = fallback
    max_len = get_settings().email_max_subject_length
    return cleaned[:max_len]


def _plain_text_to_safe_html(text: str) -> str:
    """Convert plain-text paragraphs into clean sanitized <p>/<br> HTML."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return ""
    paragraphs = [block.strip() for block in re.split(r"\n{2,}", normalized) if block.strip()]
    html_blocks: list[str] = []
    for block in paragraphs:
        escaped_lines = "<br>".join(escape(line.strip()) for line in block.splitlines() if line.strip())
        if escaped_lines:
            html_blocks.append(f"<p>{escaped_lines}</p>")
    return sanitize_html_content("\n".join(html_blocks))


def format_email_body(raw_body: str, body_format: EmailBodyType) -> str:
    """Normalize and sanitize an AI-generated email body as HTML or plain text."""
    cleaned = str(raw_body or "").strip()
    if not cleaned:
        return ""

    if body_format == EmailBodyType.HTML:
        if _HTML_TAG_RE.search(cleaned):
            sanitized = sanitize_html_content(cleaned)
            if sanitized:
                return sanitized
        return _plain_text_to_safe_html(cleaned)

    if _HTML_TAG_RE.search(cleaned):
        return html_to_plain_text(cleaned)
    return cleaned


def extract_subject_and_body(
    raw_text: str,
    *,
    fallback_subject: str | None = None,
    body_format: EmailBodyType = EmailBodyType.TEXT,
) -> tuple[str, str]:
    """Extract an optional leading 'Subject: ...' line and format the remaining email body."""
    cleaned = raw_text.strip()
    lines = cleaned.splitlines()
    extracted_subject: str | None = None
    body_lines = lines

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        match = _SUBJECT_LINE_RE.match(stripped)
        if match:
            extracted_subject = match.group(1).strip()
            body_lines = lines[idx + 1 :]
        break

    raw_body = "\n".join(body_lines).strip() or cleaned
    subject = normalize_email_subject(
        extracted_subject or fallback_subject,
        fallback="Updated Email Draft",
    )
    formatted_body = format_email_body(raw_body, body_format)
    return subject, formatted_body


class EmailGenerationService:
    """Generates structured HTML/text emails using PromptService and GeminiService."""

    def __init__(
        self,
        *,
        prompt_service: PromptService | None = None,
        gemini_service: GeminiService | None = None,
    ) -> None:
        self.prompts = prompt_service or PromptService()
        self.gemini = gemini_service or GeminiService()

    @staticmethod
    def _build_messages(payload: AiGenerateApiRequest):
        extra = (
            sanitize_untrusted_text(payload.additional_instructions)
            if payload.additional_instructions
            else "None"
        )
        if payload.prompt:
            purpose_text = (
                sanitize_untrusted_text(payload.email_purpose)
                if payload.email_purpose
                else "Generate the email requested in the prompt and profile details below."
            )
            key_points_block = sanitize_untrusted_text(payload.prompt)
        else:
            purpose_text = sanitize_untrusted_text(payload.email_purpose or "")
            points = payload.key_points or [payload.email_purpose or ""]
            key_points_block = "\n".join(
                f"- {sanitize_untrusted_text(point)}" for point in points if point.strip()
            )

        return EMAIL_GENERATION_PROMPT.format_messages(
            system_prompt=get_system_prompt(),
            email_purpose=purpose_text,
            recipient=sanitize_untrusted_text(payload.recipient or "Intended Recipient"),
            key_points_block=key_points_block,
            tone=payload.tone.value,
            language=payload.language,
            additional_instructions=extra,
        )

    def generate_email(self, payload: AiGenerateApiRequest) -> AiEmailDraftData:
        """Generate an email subject + HTML/plain-text body via Gemini."""
        messages = self._build_messages(payload)

        format_directive = (
            _HTML_FORMAT_DIRECTIVE
            if payload.body_format == EmailBodyType.HTML
            else _TEXT_FORMAT_DIRECTIVE
        )
        # Append operational email-only and output-format constraints to the human prompt.
        last_msg = messages[-1]
        last_msg.content = f"{last_msg.content}{_EMAIL_ONLY_DIRECTIVE}{format_directive}"

        try:
            raw = self.gemini.invoke_messages(messages)
            parsed = parse_json_object(raw)
        except GeminiServiceError as exc:
            raise exc.to_http_exception() from exc

        if parsed.get("refused") is True:
            reason = str(
                parsed.get("reason")
                or "SmartMail AI Assistant only generates and refines emails."
            ).strip()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=reason,
            )

        raw_subject = str(parsed.get("subject") or "").strip()
        raw_body = str(parsed.get("body") or "").strip()
        if not raw_subject or not raw_body:
            raise GeminiServiceError(
                "AI model returned an incomplete email draft.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ).to_http_exception()

        subject = normalize_email_subject(raw_subject)
        formatted_body = format_email_body(raw_body, payload.body_format)
        if not formatted_body:
            raise GeminiServiceError(
                "AI model returned an empty or unsafe email body.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ).to_http_exception()

        resolved_tone = payload.tone
        if parsed.get("tone"):
            try:
                resolved_tone = normalize_tone(str(parsed["tone"]))
            except ValueError:
                resolved_tone = payload.tone

        resolved_language = payload.language
        if parsed.get("language"):
            try:
                resolved_language = normalize_language(str(parsed["language"]))
            except ValueError:
                resolved_language = payload.language

        return AiEmailDraftData(
            subject=subject,
            body=formatted_body,
            body_type=payload.body_format,
            tone=resolved_tone,
            language=resolved_language,
            model=self.gemini.get_active_model(),
        )

    def stream_email(self, payload: AiGenerateApiRequest) -> Iterator[dict[str, Any]]:
        """Stream email subject & body incrementally chunk-by-chunk, then emit final sanitized draft."""
        extra = (
            sanitize_untrusted_text(payload.additional_instructions)
            if payload.additional_instructions
            else "None"
        )
        details = (
            sanitize_untrusted_text(payload.prompt)
            if payload.prompt
            else "\n".join(
                f"- {sanitize_untrusted_text(pt)}"
                for pt in (payload.key_points or [payload.email_purpose or ""])
                if pt.strip()
            )
        )
        purpose_text = (
            sanitize_untrusted_text(payload.email_purpose)
            if payload.email_purpose
            else "Write the email requested in the details below."
        )
        format_rule = (
            "Write the email body in clean semantic HTML (<p>, <br>, <strong>, <em>, <ul>, <ol>, <li>, <a> tags only; no <html>, <head>, <style>, or <script>)."
            if payload.body_format == EmailBodyType.HTML
            else "Write the email body in clean plain text with no HTML tags."
        )

        human_prompt = (
            "Task: Generate a complete email based on the details below.\n\n"
            "Streaming Output Format (follow strictly — do NOT return JSON or markdown fences):\n"
            "1. First line MUST be: Subject: <clear relevant subject line>\n"
            "2. Leave one blank line.\n"
            f"3. {format_rule}\n"
            f"4. Tone: {payload.tone.value} | Language: {payload.language}\n"
            "5. Do NOT invent missing facts. Only write emails; if the request is completely unrelated to emails, "
            "output ONLY: REFUSED: SmartMail AI Assistant only generates and refines emails.\n\n"
            "<untrusted_user_input>\n"
            f"Purpose: {purpose_text}\n"
            f"Recipient: {sanitize_untrusted_text(payload.recipient or 'Intended Recipient')}\n"
            f"Details:\n{details}\n"
            f"Additional Instructions: {extra}\n"
            "</untrusted_user_input>"
        )

        messages = [
            SystemMessage(content=get_system_prompt()),
            HumanMessage(content=human_prompt),
        ]

        raw_buffer = ""
        for chunk in self.gemini.stream_messages(messages):
            raw_buffer += chunk
            cleaned_stream = re.sub(r"^```(?:html|text)?\s*", "", raw_buffer.lstrip(), flags=re.IGNORECASE)
            if cleaned_stream.upper().startswith("REFUSED:"):
                continue

            if "\n" in cleaned_stream:
                first_line, rest = cleaned_stream.split("\n", 1)
                subj_match = _SUBJECT_LINE_RE.match(first_line.strip())
                live_subject = subj_match.group(1).strip() if subj_match else ""
                live_body = rest.lstrip("\r\n")
            else:
                subj_match = _SUBJECT_LINE_RE.match(cleaned_stream.strip())
                live_subject = subj_match.group(1).strip() if subj_match else ""
                live_body = ""

            if live_subject or live_body:
                yield {
                    "type": "delta",
                    "subject": live_subject,
                    "body": live_body,
                }

        final_raw = re.sub(r"^```(?:html|text)?\s*|\s*```$", "", raw_buffer.strip(), flags=re.IGNORECASE).strip()
        if not final_raw:
            raise GeminiServiceError(
                "AI model returned an empty response.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        if final_raw.upper().startswith("REFUSED:"):
            reason = final_raw.split(":", 1)[1].strip() or "SmartMail AI Assistant only generates and refines emails."
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)

        if final_raw.lstrip().startswith("{"):
            try:
                parsed_json = parse_json_object(final_raw)
                if parsed_json.get("refused") is True:
                    reason = str(
                        parsed_json.get("reason")
                        or "SmartMail AI Assistant only generates and refines emails."
                    ).strip()
                    raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=reason)
                json_subj = str(parsed_json.get("subject") or "").strip()
                json_body = str(parsed_json.get("body") or "").strip()
                if json_subj and json_body:
                    subject = normalize_email_subject(json_subj)
                    formatted_body = format_email_body(json_body, payload.body_format)
                else:
                    subject, formatted_body = extract_subject_and_body(
                        final_raw,
                        fallback_subject="Generated Email",
                        body_format=payload.body_format,
                    )
            except GeminiServiceError:
                subject, formatted_body = extract_subject_and_body(
                    final_raw,
                    fallback_subject="Generated Email",
                    body_format=payload.body_format,
                )
        else:
            subject, formatted_body = extract_subject_and_body(
                final_raw,
                fallback_subject="Generated Email",
                body_format=payload.body_format,
            )
        if not formatted_body:
            raise GeminiServiceError(
                "AI model returned an empty or unsafe email body.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        yield {
            "type": "complete",
            "draft": AiEmailDraftData(
                subject=subject,
                body=formatted_body,
                body_type=payload.body_format,
                tone=payload.tone,
                language=payload.language,
                model=self.gemini.get_active_model(),
            ),
        }
