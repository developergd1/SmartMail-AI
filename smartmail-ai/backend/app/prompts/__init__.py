"""Reusable LangChain prompt templates for SmartMail AI."""

from app.prompts.email_generation import EMAIL_GENERATION_PROMPT
from app.prompts.email_rewrite import EMAIL_REWRITE_PROMPT
from app.prompts.language_conversion import (
    LANGUAGE_CONVERSION_PROMPT,
    LANGUAGE_GUIDELINES,
)
from app.prompts.system_prompt import COMMON_SYSTEM_PROMPT, get_system_prompt
from app.prompts.tone_conversion import TONE_CONVERSION_PROMPT, TONE_GUIDELINES

__all__ = [
    "COMMON_SYSTEM_PROMPT",
    "EMAIL_GENERATION_PROMPT",
    "EMAIL_REWRITE_PROMPT",
    "LANGUAGE_CONVERSION_PROMPT",
    "LANGUAGE_GUIDELINES",
    "TONE_CONVERSION_PROMPT",
    "TONE_GUIDELINES",
    "get_system_prompt",
]
