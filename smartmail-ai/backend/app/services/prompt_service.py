"""Centralized prompt assembly service using LangChain ChatPromptTemplate."""

import re

from langchain_core.messages import BaseMessage
from langchain_core.prompts import ChatPromptTemplate

from app.prompts import (
    EMAIL_GENERATION_PROMPT,
    EMAIL_REWRITE_PROMPT,
    LANGUAGE_CONVERSION_PROMPT,
    LANGUAGE_GUIDELINES,
    TONE_CONVERSION_PROMPT,
    TONE_GUIDELINES,
    get_system_prompt,
)
from app.schemas.ai_assistant import (
    EmailGenerationRequest,
    EmailRewriteRequest,
    EmailTone,
    LanguageConversionRequest,
    ToneConversionRequest,
)

_DELIMITER_TAG_RE = re.compile(
    r"</?untrusted_(?:email_content|user_input)>",
    re.IGNORECASE,
)


def sanitize_untrusted_text(value: str) -> str:
    """Neutralize XML-like delimiter tags inside untrusted user input."""
    return _DELIMITER_TAG_RE.sub("[redacted-tag]", value).strip()


class PromptService:
    """Validates task inputs, selects prompt templates, and formats LangChain messages."""

    @staticmethod
    def _format_messages(
        template: ChatPromptTemplate,
        **variables: object,
    ) -> list[BaseMessage]:
        return template.format_messages(
            system_prompt=get_system_prompt(),
            **variables,
        )

    def get_email_generation_prompt(
        self,
        request: EmailGenerationRequest | None = None,
        *,
        email_purpose: str | None = None,
        recipient: str | None = None,
        key_points: list[str] | None = None,
        tone: EmailTone | str = EmailTone.PROFESSIONAL,
        language: str = "English",
        additional_instructions: str | None = None,
    ) -> list[BaseMessage]:
        """Validate inputs and format LangChain messages for email generation."""
        validated = (
            request
            if request is not None
            else EmailGenerationRequest(
                email_purpose=email_purpose or "",
                recipient=recipient or "",
                key_points=key_points or [],
                tone=tone,
                language=language,
                additional_instructions=additional_instructions,
            )
        )

        key_points_block = "\n".join(
            f"- {sanitize_untrusted_text(point)}" for point in validated.key_points
        )
        extra = (
            sanitize_untrusted_text(validated.additional_instructions)
            if validated.additional_instructions
            else "None"
        )

        return self._format_messages(
            EMAIL_GENERATION_PROMPT,
            email_purpose=sanitize_untrusted_text(validated.email_purpose),
            recipient=sanitize_untrusted_text(validated.recipient),
            key_points_block=key_points_block,
            tone=validated.tone.value,
            language=validated.language,
            additional_instructions=extra,
        )

    def get_email_rewrite_prompt(
        self,
        request: EmailRewriteRequest | None = None,
        *,
        existing_email: str | None = None,
        improvement_instruction: str | None = None,
        tone: EmailTone | str = EmailTone.PROFESSIONAL,
        language: str = "English",
    ) -> list[BaseMessage]:
        """Validate inputs and format LangChain messages for email rewriting."""
        validated = (
            request
            if request is not None
            else EmailRewriteRequest(
                existing_email=existing_email or "",
                improvement_instruction=improvement_instruction or "",
                tone=tone,
                language=language,
            )
        )

        return self._format_messages(
            EMAIL_REWRITE_PROMPT,
            existing_email=sanitize_untrusted_text(validated.existing_email),
            improvement_instruction=sanitize_untrusted_text(
                validated.improvement_instruction
            ),
            tone=validated.tone.value,
            language=validated.language,
        )

    def get_tone_conversion_prompt(
        self,
        request: ToneConversionRequest | None = None,
        *,
        existing_email: str | None = None,
        target_tone: EmailTone | str | None = None,
        additional_instructions: str | None = None,
    ) -> list[BaseMessage]:
        """Validate inputs and format LangChain messages for tone conversion."""
        validated = (
            request
            if request is not None
            else ToneConversionRequest(
                existing_email=existing_email or "",
                target_tone=target_tone if target_tone is not None else "",
                additional_instructions=additional_instructions,
            )
        )

        extra = (
            sanitize_untrusted_text(validated.additional_instructions)
            if validated.additional_instructions
            else "None"
        )
        return self._format_messages(
            TONE_CONVERSION_PROMPT,
            existing_email=sanitize_untrusted_text(validated.existing_email),
            target_tone=validated.target_tone.value,
            tone_guidance=TONE_GUIDELINES[validated.target_tone],
            additional_instructions=extra,
        )

    def get_language_conversion_prompt(
        self,
        request: LanguageConversionRequest | None = None,
        *,
        existing_email: str | None = None,
        target_language: str | None = None,
        additional_instructions: str | None = None,
    ) -> list[BaseMessage]:
        """Validate inputs and format LangChain messages for language translation."""
        validated = (
            request
            if request is not None
            else LanguageConversionRequest(
                existing_email=existing_email or "",
                target_language=target_language or "",
                additional_instructions=additional_instructions,
            )
        )

        extra = (
            sanitize_untrusted_text(validated.additional_instructions)
            if validated.additional_instructions
            else "None"
        )
        guidance = LANGUAGE_GUIDELINES.get(
            validated.target_language,
            f"Natural, idiomatic business {validated.target_language}.",
        )
        return self._format_messages(
            LANGUAGE_CONVERSION_PROMPT,
            existing_email=sanitize_untrusted_text(validated.existing_email),
            target_language=validated.target_language,
            language_guidance=guidance,
            additional_instructions=extra,
        )
