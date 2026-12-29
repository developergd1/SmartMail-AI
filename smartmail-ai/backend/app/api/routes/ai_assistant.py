"""Workspace-isolated Phase 6 AI Email Assistant API routes."""

import json
import re

from email_validator import EmailNotValidError, validate_email
from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.dependencies.auth import AuthContext, require_approved_user
from app.middleware.rate_limiter import enforce_rate_limit
from app.schemas.ai_assistant import (
    AiAssistantActionResponse,
    AiConversationDetailResponse,
    AiConversationListResponse,
    AiGenerateApiRequest,
    AiLanguageApiRequest,
    AiRecipientExtractData,
    AiRecipientExtractResponse,
    AiRewriteApiRequest,
    AiToneApiRequest,
    ExcludedRecipientItem,
    ExtractedRecipientItem,
)
from app.services.conversation_service import ConversationService
from app.services.email_generation_service import EmailGenerationService
from app.services.email_rewrite_service import EmailRewriteService
from app.services.gemini_service import GeminiServiceError
from app.services.spreadsheet_parser_service import (
    SpreadsheetParserService,
    detect_column_mapping,
)

router = APIRouter(prefix="/ai-assistant", tags=["AI Assistant"])

_EMAIL_CANDIDATE_RE = re.compile(
    r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}",
)


def _try_normalize_email(raw_value: str) -> str | None:
    cleaned = raw_value.strip().strip("<>\"'(),;:")
    if not cleaned or "@" not in cleaned:
        return None
    if cleaned.lower().startswith("mailto:"):
        cleaned = cleaned[7:].strip()
    try:
        result = validate_email(cleaned, check_deliverability=False)
        return result.normalized.lower()
    except EmailNotValidError:
        return None


def _extract_emails_from_cell(raw_value: str) -> list[str]:
    """Extract and validate one or more email addresses from any cell text."""
    text = str(raw_value or "").strip()
    if not text or "@" not in text:
        return []
    direct = _try_normalize_email(text)
    if direct:
        return [direct]
    found: list[str] = []
    for match in _EMAIL_CANDIDATE_RE.findall(text):
        normalized = _try_normalize_email(match)
        if normalized and normalized not in found:
            found.append(normalized)
    return found


@router.post(
    "/generate",
    response_model=AiAssistantActionResponse,
    summary="Generate a new HTML or plain-text email draft using Gemini + LangChain",
)
def generate_email_draft(
    payload: AiGenerateApiRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> AiAssistantActionResponse:
    enforce_rate_limit(
        request,
        scope="ai_assistant",
        max_attempts=30,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = EmailGenerationService()
    draft = service.generate_email(payload)

    prompt_summary = payload.prompt or payload.email_purpose or "Generate email"
    conversations = ConversationService()
    conversation_id, message_id = conversations.append_turn(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=payload.conversation_id,
        action="generate",
        prompt_text=prompt_summary,
        draft=draft,
    )
    draft.conversation_id = conversation_id
    draft.message_id = message_id

    return AiAssistantActionResponse(
        success=True,
        message="Email draft generated successfully.",
        data=draft,
    )


@router.post(
    "/generate/stream",
    summary="Stream a generated HTML or plain-text email draft token-by-token via SSE",
)
def stream_email_draft(
    payload: AiGenerateApiRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> StreamingResponse:
    enforce_rate_limit(
        request,
        scope="ai_assistant",
        max_attempts=30,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = EmailGenerationService()
    prompt_summary = payload.prompt or payload.email_purpose or "Generate email"

    def event_stream():
        # Flush initial SSE comment immediately so proxies/browsers keep the stream open
        # while thinking models (e.g. Gemma 4) prepare the first visible email token.
        yield ": stream-open\n\n"
        try:
            for item in service.stream_email(payload):
                if item["type"] == "delta":
                    data_json = json.dumps(
                        {"subject": item["subject"], "body": item["body"]}
                    )
                    yield f"event: delta\ndata: {data_json}\n\n"
                elif item["type"] == "complete":
                    draft = item["draft"]
                    conversation_id, message_id = ConversationService().append_turn(
                        workspace_id=auth.workspace_id,
                        owner_user_id=auth.user_id,
                        conversation_id=payload.conversation_id,
                        action="generate",
                        prompt_text=prompt_summary,
                        draft=draft,
                    )
                    draft.conversation_id = conversation_id
                    draft.message_id = message_id
                    done_json = json.dumps(
                        {
                            "success": True,
                            "message": "Email draft generated successfully.",
                            "data": draft.model_dump(mode="json"),
                        }
                    )
                    yield f"event: done\ndata: {done_json}\n\n"
        except HTTPException as exc:
            err_json = json.dumps({"detail": exc.detail})
            yield f"event: error\ndata: {err_json}\n\n"
        except GeminiServiceError as exc:
            err_json = json.dumps({"detail": str(exc)})
            yield f"event: error\ndata: {err_json}\n\n"
        except Exception:
            err_json = json.dumps({"detail": "AI email streaming failed unexpectedly."})
            yield f"event: error\ndata: {err_json}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post(
    "/rewrite",
    response_model=AiAssistantActionResponse,
    summary="Rewrite and improve an existing email draft",
)
def rewrite_email_draft(
    payload: AiRewriteApiRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> AiAssistantActionResponse:
    enforce_rate_limit(
        request,
        scope="ai_assistant",
        max_attempts=30,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = EmailRewriteService()
    draft = service.rewrite_email(payload)

    conversations = ConversationService()
    conversation_id, message_id = conversations.append_turn(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=payload.conversation_id,
        action="rewrite",
        prompt_text=payload.improvement_instruction,
        draft=draft,
    )
    draft.conversation_id = conversation_id
    draft.message_id = message_id

    return AiAssistantActionResponse(
        success=True,
        message="Email draft rewritten successfully.",
        data=draft,
    )


@router.post(
    "/tone",
    response_model=AiAssistantActionResponse,
    summary="Convert the tone of an existing email draft",
)
def convert_email_tone(
    payload: AiToneApiRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> AiAssistantActionResponse:
    enforce_rate_limit(
        request,
        scope="ai_assistant",
        max_attempts=30,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = EmailRewriteService()
    draft = service.convert_tone(payload)

    conversations = ConversationService()
    conversation_id, message_id = conversations.append_turn(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=payload.conversation_id,
        action="tone",
        prompt_text=f"Convert tone to {payload.target_tone.value}",
        draft=draft,
    )
    draft.conversation_id = conversation_id
    draft.message_id = message_id

    return AiAssistantActionResponse(
        success=True,
        message=f"Email tone converted to {payload.target_tone.value}.",
        data=draft,
    )


@router.post(
    "/language",
    response_model=AiAssistantActionResponse,
    summary="Translate and localize an existing email draft",
)
def convert_email_language(
    payload: AiLanguageApiRequest,
    request: Request,
    auth: AuthContext = Depends(require_approved_user),
) -> AiAssistantActionResponse:
    enforce_rate_limit(
        request,
        scope="ai_assistant",
        max_attempts=30,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    service = EmailRewriteService()
    draft = service.convert_language(payload)

    conversations = ConversationService()
    conversation_id, message_id = conversations.append_turn(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=payload.conversation_id,
        action="language",
        prompt_text=f"Translate email to {payload.target_language}",
        draft=draft,
    )
    draft.conversation_id = conversation_id
    draft.message_id = message_id

    return AiAssistantActionResponse(
        success=True,
        message=f"Email translated to {payload.target_language}.",
        data=draft,
    )


@router.get(
    "/conversations",
    response_model=AiConversationListResponse,
    summary="List AI Assistant conversation threads for the authenticated user",
)
def list_conversations(
    limit: int = Query(default=20, ge=1, le=50),
    auth: AuthContext = Depends(require_approved_user),
) -> AiConversationListResponse:
    items = ConversationService().list_conversations(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        limit=limit,
    )
    return AiConversationListResponse(success=True, data=items)


@router.get(
    "/conversations/{conversation_id}",
    response_model=AiConversationDetailResponse,
    summary="Get a full AI Assistant conversation thread",
)
def get_conversation(
    conversation_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> AiConversationDetailResponse:
    detail = ConversationService().get_conversation(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=conversation_id,
    )
    return AiConversationDetailResponse(success=True, data=detail)


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete an AI Assistant conversation thread",
)
def delete_conversation(
    conversation_id: str,
    auth: AuthContext = Depends(require_approved_user),
) -> dict[str, object]:
    ConversationService().delete_conversation(
        workspace_id=auth.workspace_id,
        owner_user_id=auth.user_id,
        conversation_id=conversation_id,
    )
    return {"success": True, "message": "Conversation deleted."}


_MAX_EXCLUDED_ITEMS = 2000


def _describe_invalid_reason(raw_value: str) -> str:
    cleaned = raw_value.strip()
    if not cleaned:
        return "Empty value"
    if "@" not in cleaned:
        return "Missing '@' symbol (not an email address)"
    if any(ch.isspace() for ch in cleaned):
        return "Contains spaces or invalid characters"
    try:
        validate_email(cleaned, check_deliverability=False)
        return "Could not extract a valid email address"
    except EmailNotValidError as exc:
        msg = str(exc).strip()
        return msg[:140] if msg else "Invalid email format"


@router.post(
    "/recipients/extract",
    response_model=AiRecipientExtractResponse,
    summary="Parse a CSV, XLSX, or XLS file and auto-extract all valid recipient emails",
)
async def extract_recipients_from_spreadsheet(
    request: Request,
    file: UploadFile = File(...),
    auth: AuthContext = Depends(require_approved_user),
) -> AiRecipientExtractResponse:
    enforce_rate_limit(
        request,
        scope="ai_recipient_extract",
        max_attempts=20,
        window_seconds=300,
        subject_key=auth.user_id,
    )
    content = await file.read()
    parser = SpreadsheetParserService()
    file_format, sheets = parser.read_workbook_sheets(
        filename=file.filename or "",
        content_type=file.content_type,
        content=content,
    )

    seen_emails: dict[str, int] = {}
    recipients: list[ExtractedRecipientItem] = []
    duplicates: list[ExcludedRecipientItem] = []
    invalid_items: list[ExcludedRecipientItem] = []
    duplicate_count = 0
    invalid_samples: list[str] = []
    invalid_count = 0
    total_rows = 0

    for sheet_name, raw_rows in sheets.items():
        if not raw_rows:
            continue

        first_row = [str(cell or "").strip() for cell in raw_rows[0]]
        first_row_has_email = any(_extract_emails_from_cell(cell) for cell in first_row)

        if first_row_has_email:
            headers = [f"Column_{idx + 1}" for idx in range(len(first_row))]
            data_rows = raw_rows
            start_row_num = 1
        else:
            headers = [h or f"Column_{idx + 1}" for idx, h in enumerate(first_row)]
            data_rows = raw_rows[1:]
            start_row_num = 2

        mapping, _ = detect_column_mapping(headers)
        email_idx = headers.index(mapping.email) if mapping.email and mapping.email in headers else None
        name_idx = headers.index(mapping.name) if mapping.name and mapping.name in headers else None
        company_idx = headers.index(mapping.company) if mapping.company and mapping.company in headers else None

        for offset, raw_row in enumerate(data_rows):
            cells = [str(cell or "").strip() for cell in raw_row]
            if not any(cells):
                continue
            total_rows += 1
            row_number = start_row_num + offset

            name_val = cells[name_idx] if (name_idx is not None and name_idx < len(cells)) else ""
            company_val = cells[company_idx] if (company_idx is not None and company_idx < len(cells)) else ""

            row_emails: list[str] = []
            if email_idx is not None and email_idx < len(cells):
                row_emails = _extract_emails_from_cell(cells[email_idx])

            # Auto-scan all columns if mapped column was empty or mismatched (e.g. "Email Status").
            if not row_emails:
                for cell in cells:
                    extracted = _extract_emails_from_cell(cell)
                    if extracted:
                        row_emails.extend(extracted)

            if not row_emails:
                # Only record as invalid if a dedicated email column had a non-empty malformed value.
                if email_idx is not None and email_idx < len(cells) and cells[email_idx]:
                    raw_bad = cells[email_idx]
                    invalid_count += 1
                    if len(invalid_samples) < 10:
                        invalid_samples.append(raw_bad[:120])
                    if len(invalid_items) < _MAX_EXCLUDED_ITEMS:
                        invalid_items.append(
                            ExcludedRecipientItem(
                                raw_value=raw_bad[:200],
                                email=None,
                                name=name_val or None,
                                company=company_val or None,
                                row_number=row_number,
                                sheet_name=sheet_name,
                                reason=_describe_invalid_reason(raw_bad),
                            )
                        )
                continue

            for normalized in row_emails:
                if normalized in seen_emails:
                    first_seen = seen_emails[normalized]
                    duplicate_count += 1
                    if len(duplicates) < _MAX_EXCLUDED_ITEMS:
                        duplicates.append(
                            ExcludedRecipientItem(
                                raw_value=normalized,
                                email=normalized,
                                name=name_val or None,
                                company=company_val or None,
                                row_number=row_number,
                                sheet_name=sheet_name,
                                reason=f"Duplicate email (already in Row {first_seen})",
                                first_seen_row=first_seen,
                            )
                        )
                    continue
                seen_emails[normalized] = row_number
                recipients.append(
                    ExtractedRecipientItem(
                        email=normalized,
                        name=name_val or None,
                        company=company_val or None,
                        row_number=row_number,
                        sheet_name=sheet_name,
                    )
                )

    safe_filename = (file.filename or "recipients").strip() or "recipients"
    data = AiRecipientExtractData(
        filename=safe_filename,
        file_format=file_format,  # type: ignore[arg-type]
        total_rows=total_rows,
        valid_count=len(recipients),
        duplicate_count=duplicate_count,
        invalid_count=invalid_count,
        recipients=recipients,
        duplicates=duplicates,
        invalid_items=invalid_items,
        invalid_samples=invalid_samples,
    )
    return AiRecipientExtractResponse(
        success=True,
        message=f"Extracted {len(recipients)} unique valid recipient(s) from {data.filename}.",
        data=data,
    )
