"""Reuses GeminiService + PromptService to generate a single campaign template once."""

from app.prompts import get_system_prompt
from app.prompts.campaign_generation import CAMPAIGN_GENERATION_PROMPT
from app.schemas.campaign import CampaignAIGenerateData, CampaignAIGenerateRequest
from app.services.email_validation_service import sanitize_html_content
from app.services.gemini_service import GeminiService, GeminiServiceError, parse_json_object
from app.services.personalization_service import extract_template_placeholders
from app.services.prompt_service import sanitize_untrusted_text


class CampaignAIService:
    """Generates reusable placeholder-aware campaign templates via existing GeminiService."""

    def __init__(self, gemini_service: GeminiService | None = None) -> None:
        self.gemini = gemini_service or GeminiService()

    def generate_campaign_template(
        self,
        payload: CampaignAIGenerateRequest,
    ) -> CampaignAIGenerateData:
        placeholders = payload.available_placeholders or ["name", "email", "company", "designation"]
        formatted_points = "\n".join(
            f"- {sanitize_untrusted_text(pt)}"
            for pt in payload.key_points
            if pt and pt.strip()
        ) or "- Highlight value clearly"

        messages = CAMPAIGN_GENERATION_PROMPT.format_messages(
            system_prompt=get_system_prompt(),
            available_placeholders=", ".join(f"{{{{{p}}}}}" for p in placeholders),
            campaign_purpose=sanitize_untrusted_text(payload.campaign_purpose),
            target_audience=sanitize_untrusted_text(payload.target_audience),
            product_or_service=sanitize_untrusted_text(payload.product_or_service or "Not specified"),
            key_points=formatted_points,
            tone=payload.tone,
            language=payload.language,
            call_to_action=sanitize_untrusted_text(payload.call_to_action or "Reply to schedule a brief call"),
        )

        try:
            raw = self.gemini.invoke_messages(messages)
            parsed = parse_json_object(raw)
        except GeminiServiceError as exc:
            raise exc.to_http_exception() from exc

        subject = str(parsed.get("subject") or "").strip().replace("\r", " ").replace("\n", " ")
        body = sanitize_html_content(str(parsed.get("body") or "").strip())
        if not subject or not body:
            raise GeminiServiceError("AI returned an incomplete campaign email template.").to_http_exception()

        alt_raw = parsed.get("alternative_subjects")
        alternatives = (
            [str(s).strip().replace("\r", " ").replace("\n", " ") for s in alt_raw if str(s).strip()][:3]
            if isinstance(alt_raw, list)
            else []
        )
        used = extract_template_placeholders(f"{subject}\n{body}")

        return CampaignAIGenerateData(
            subject=subject[:255],
            body=body,
            alternative_subjects=alternatives,
            used_placeholders=used,
            model=self.gemini.get_active_model(),
        )
