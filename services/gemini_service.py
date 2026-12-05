"""
services/gemini_service.py
Centralized Google Gemini API wrapper using configurable model & timeout settings,
structured Pydantic outputs, and resilient retry/error handling.
"""

import logging
import time
from typing import Any, Type, TypeVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


class GeminiConfigurationError(Exception):
    """Raised when GEMINI_API_KEY is missing or invalid."""


class GeminiServiceError(Exception):
    """Raised when the Gemini API fails after retries or returns an unusable response."""


class GeminiValidationError(GeminiServiceError):
    """Raised when the AI response fails Pydantic schema validation."""


class GeminiService:
    """Wrapper around the official Google GenAI SDK with structured JSON validation."""

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: int = 45,
        max_retries: int = 2,
        client: Any = None,
    ):
        self.api_key = (api_key or "").strip()
        self.model = (model or "gemini-4-hydrogen").strip()
        self.timeout_seconds = timeout_seconds
        self.max_retries = max_retries
        self._client = client

    def _get_client(self) -> Any:
        if self._client is not None:
            return self._client
        if not self.api_key or self.api_key == "your-gemini-api-key-here":
            raise GeminiConfigurationError(
                "GEMINI_API_KEY is not configured. Set a valid Gemini API key in your .env file."
            )
        self._client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(timeout=max(1, self.timeout_seconds) * 1000),
        )
        return self._client

    def parse_structured(
        self,
        system_prompt: str,
        user_prompt: str,
        response_model: Type[T],
        temperature: float = 0.1,
    ) -> T:
        """
        Call Gemini with structured output schema and validate against `response_model`.
        Retries transient network/rate-limit/5xx errors with exponential backoff.
        """
        client = self._get_client()
        last_error: Exception | None = None

        for attempt in range(self.max_retries + 1):
            try:
                response = client.models.generate_content(
                    model=self.model,
                    contents=user_prompt,
                    config=types.GenerateContentConfig(
                        system_instruction=system_prompt,
                        temperature=temperature,
                        response_mime_type="application/json",
                        response_schema=response_model,
                    ),
                )

                parsed = getattr(response, "parsed", None)
                if parsed is not None:
                    if isinstance(parsed, response_model):
                        return parsed
                    if isinstance(parsed, BaseModel):
                        return response_model.model_validate(parsed.model_dump())
                    return response_model.model_validate(parsed)

                raw_text = getattr(response, "text", None)
                if not raw_text:
                    raise GeminiValidationError("Gemini returned an empty response body.")
                return response_model.model_validate_json(raw_text)

            except ValidationError as exc:
                logger.error("Pydantic validation failed for Gemini output: %s", exc)
                raise GeminiValidationError(
                    "AI output did not match the expected structured schema."
                ) from exc
            except errors.APIError as exc:
                last_error = exc
                status_code = getattr(exc, "code", None)
                err_msg = str(exc).lower()
                if status_code in (401, 403) or "api key not valid" in err_msg:
                    raise GeminiConfigurationError(
                        "Gemini authentication failed. Please verify your GEMINI_API_KEY."
                    ) from exc

                is_transient = status_code in (408, 429, 500, 502, 503, 504)
                if is_transient and attempt < self.max_retries:
                    backoff = 1.5 * (2 ** attempt)
                    logger.warning(
                        "Transient Gemini API error (code=%s). Retrying in %.1fs...",
                        status_code,
                        backoff,
                    )
                    time.sleep(backoff)
                    continue
                raise GeminiServiceError(
                    f"Gemini API request failed (status {status_code}): {exc}"
                ) from exc
            except (TimeoutError, ConnectionError, OSError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    backoff = 1.5 * (2 ** attempt)
                    logger.warning(
                        "Transient network error (%s). Retrying in %.1fs...",
                        type(exc).__name__,
                        backoff,
                    )
                    time.sleep(backoff)
                    continue
                raise GeminiServiceError(
                    f"Gemini request failed after {self.max_retries + 1} attempts ({type(exc).__name__})."
                ) from exc

        raise GeminiServiceError(f"Gemini request failed: {last_error}")
