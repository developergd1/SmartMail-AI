"""LangChain + Google Gemini model initialization and invocation service."""

import json
import re
from typing import Any, Iterator

from fastapi import HTTPException, status
from langchain_core.messages import BaseMessage
from langchain_google_genai import ChatGoogleGenerativeAI

from app.core.config import get_settings
from app.core.logging import logger

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


class GeminiServiceError(Exception):
    """Sanitized exception raised when Gemini invocation or parsing fails."""

    def __init__(self, message: str, *, status_code: int = status.HTTP_502_BAD_GATEWAY) -> None:
        super().__init__(message)
        self.status_code = status_code

    def to_http_exception(self) -> HTTPException:
        return HTTPException(status_code=self.status_code, detail=str(self))


def _map_gemini_exception(exc: Exception, *, operation: str) -> GeminiServiceError:
    """Map upstream Gemini/LangChain exceptions into sanitized HTTP errors."""
    msg = str(exc).lower()
    logger.warning("Gemini %s failed (%s).", operation, type(exc).__name__)
    if "429" in msg or "quota" in msg or "resource_exhausted" in msg:
        return GeminiServiceError(
            "Gemini API rate limit or quota exceeded. Please retry shortly.",
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
    if "timeout" in msg or "timed out" in msg or "deadline" in msg:
        return GeminiServiceError(
            "Gemini AI request timed out. Please try again.",
            status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        )
    if "api key" in msg or "permission" in msg or "401" in msg or "403" in msg:
        return GeminiServiceError(
            "Gemini API authentication failed.",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return GeminiServiceError(
        f"AI {operation} failed due to an upstream model error.",
        status_code=status.HTTP_502_BAD_GATEWAY,
    )


def _normalize_response_content(content: Any) -> str:
    """Normalize string or multimodal part lists returned by ChatGoogleGenerativeAI."""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                if item.get("type") == "thinking":
                    continue
                if isinstance(item.get("text"), str):
                    parts.append(item["text"])
        return "".join(parts).strip()
    return str(content or "").strip()


def parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw Gemini output, stripping optional code fences."""
    cleaned = raw_text.strip()
    if not cleaned:
        raise GeminiServiceError(
            "AI model returned an empty response.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )

    fence_match = _JSON_FENCE_RE.search(cleaned)
    candidate = fence_match.group(1).strip() if fence_match else cleaned

    if not candidate.startswith("{"):
        start = candidate.find("{")
        end = candidate.rfind("}")
        if start != -1 and end > start:
            candidate = candidate[start : end + 1]

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise GeminiServiceError(
            "AI model returned an unexpected non-JSON response format.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from exc

    if not isinstance(parsed, dict):
        raise GeminiServiceError(
            "AI model response must be a JSON object.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        )
    return parsed


class GeminiService:
    """Owns ChatGoogleGenerativeAI initialization and message invocation."""

    def get_active_model(self) -> str:
        """Return the configured Gemini/Gemma model name."""
        return get_settings().gemini_model

    def _require_api_key(self) -> str:
        settings = get_settings()
        if not settings.google_api_key:
            raise GeminiServiceError(
                "Gemini API key is not configured in backend/.env.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return settings.google_api_key

    def build_model(
        self,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> ChatGoogleGenerativeAI:
        """Create a configured ChatGoogleGenerativeAI instance."""
        settings = get_settings()
        api_key = self._require_api_key()
        model_name = settings.gemini_model
        resolved_temp = settings.gemini_temperature if temperature is None else temperature
        resolved_tokens = (
            settings.gemini_max_output_tokens
            if max_output_tokens is None
            else max_output_tokens
        )

        return ChatGoogleGenerativeAI(
            model=model_name,
            google_api_key=api_key,
            temperature=resolved_temp,
            max_output_tokens=resolved_tokens,
            timeout=settings.gemini_timeout_seconds,
            convert_system_message_to_human=model_name.lower().startswith("gemma"),
        )

    def invoke_messages(
        self,
        messages: list[BaseMessage] | str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> str:
        """Invoke the configured Gemini model with LangChain messages and return text."""
        llm = self.build_model(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        try:
            response = llm.invoke(messages)
        except Exception as exc:
            raise _map_gemini_exception(exc, operation="generation") from exc

        text = _normalize_response_content(getattr(response, "content", response))
        if not text:
            raise GeminiServiceError(
                "AI model returned an empty response.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        return text

    def invoke_structured_json(
        self,
        messages: list[BaseMessage] | str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> dict[str, Any]:
        """Invoke Gemini with LangChain messages and parse a JSON object response."""
        raw = self.invoke_messages(
            messages,
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        return parse_json_object(raw)

    def stream_messages(
        self,
        messages: list[BaseMessage] | str,
        *,
        temperature: float | None = None,
        max_output_tokens: int | None = None,
    ) -> Iterator[str]:
        """Stream normalized text chunks from the configured Gemini model."""
        llm = self.build_model(
            temperature=temperature,
            max_output_tokens=max_output_tokens,
        )
        try:
            for chunk in llm.stream(messages):
                raw_content = getattr(chunk, "content", chunk)
                if isinstance(raw_content, str):
                    text = raw_content
                elif isinstance(raw_content, list):
                    text = "".join(
                        part
                        if isinstance(part, str)
                        else ""
                        if isinstance(part, dict) and part.get("type") == "thinking"
                        else str(part.get("text", ""))
                        for part in raw_content
                        if isinstance(part, (str, dict))
                    )
                else:
                    text = str(raw_content or "")
                if text:
                    yield text
        except Exception as exc:
            raise _map_gemini_exception(exc, operation="streaming") from exc
