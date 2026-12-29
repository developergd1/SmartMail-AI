"""Manual evaluation script for live Gemini prompt quality verification.

Usage (from smartmail-ai/backend):
    .venv/bin/python manual_prompt_eval.py
"""

from app.schemas.ai_assistant import EmailGenerationRequest, EmailGenerationResponse, EmailTone
from app.services.gemini_service import GeminiService
from app.services.prompt_service import PromptService


def main() -> None:
    prompt_service = PromptService()
    gemini_service = GeminiService()

    print(f"Using model: {gemini_service.get_active_model()}")

    gen_req = EmailGenerationRequest(
        purpose="Request a project update",
        recipient="Project Manager",
        key_points=[
            "Ask for current project status",
            "Request expected completion date",
        ],
        tone=EmailTone.PROFESSIONAL,
        language="English",
        additional_instructions="Keep it concise",
    )
    gen_messages = prompt_service.get_email_generation_prompt(gen_req)
    gen_result = EmailGenerationResponse(**gemini_service.invoke_structured_json(gen_messages))
    print("\n--- Email Generation ---")
    print(gen_result.model_dump_json(indent=2))

    rewrite_messages = prompt_service.get_email_rewrite_prompt(
        existing_email="hey sir send me the report fast",
        improvement_instruction="Make it professional and polite.",
        tone=EmailTone.PROFESSIONAL,
        language="English",
    )
    print("\n--- Email Rewrite ---")
    print(gemini_service.invoke_messages(rewrite_messages))

    tone_messages = prompt_service.get_tone_conversion_prompt(
        existing_email="Send me the documents today.",
        target_tone=EmailTone.POLITE,
    )
    print("\n--- Tone Conversion (Polite) ---")
    print(gemini_service.invoke_messages(tone_messages))

    hinglish_messages = prompt_service.get_language_conversion_prompt(
        existing_email="Please share the project update.",
        target_language="Hinglish",
    )
    print("\n--- Language Conversion (Hinglish) ---")
    print(gemini_service.invoke_messages(hinglish_messages))


if __name__ == "__main__":
    main()
