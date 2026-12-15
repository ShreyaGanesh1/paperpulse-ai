"""Provider-neutral answer generation with an OpenAI-compatible chat endpoint."""

from __future__ import annotations

import os
from dataclasses import dataclass

import httpx


class LLMError(RuntimeError):
    """Base error for model configuration and provider failures."""

    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class MissingAPIKeyError(LLMError):
    """Raised when a real model call is requested without credentials."""

    def __init__(self):
        super().__init__("AI answers are not configured. Set OPENAI_API_KEY in the backend environment.", 503)


@dataclass(frozen=True)
class LLMConfig:
    api_key: str
    model: str
    base_url: str
    timeout_seconds: float

    @classmethod
    def from_env(cls) -> "LLMConfig":
        key = os.getenv("OPENAI_API_KEY", "").strip()
        if not key:
            raise MissingAPIKeyError()
        try:
            timeout_seconds = float(os.getenv("LLM_TIMEOUT_SECONDS", "30"))
        except ValueError as exc:
            raise LLMError("LLM_TIMEOUT_SECONDS must be a positive number.", 503) from exc
        if timeout_seconds <= 0:
            raise LLMError("LLM_TIMEOUT_SECONDS must be a positive number.", 503)
        base_url = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
        if not base_url.startswith(("https://", "http://")):
            raise LLMError("OPENAI_BASE_URL must be an HTTP or HTTPS URL.", 503)
        return cls(
            api_key=key,
            model=os.getenv("OPENAI_MODEL", "").strip() or "gpt-5.4-mini",
            base_url=base_url,
            timeout_seconds=timeout_seconds,
        )


def generate_answer(system_prompt: str, user_prompt: str) -> str:
    """Call a configurable OpenAI-compatible chat completion provider."""
    config = LLMConfig.from_env()
    try:
        response = httpx.post(
            f"{config.base_url}/chat/completions",
            headers={"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"},
            json={
                "model": config.model,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "max_completion_tokens": 900,
            },
            timeout=config.timeout_seconds,
        )
        if response.status_code == 429:
            raise LLMError("The AI provider is rate-limiting requests. Please try again shortly.", 429)
        if response.status_code in (401, 403):
            raise LLMError("The AI provider rejected the configured credentials.", 503)
        if response.status_code >= 500:
            raise LLMError("The AI provider is temporarily unavailable.", 502)
        response.raise_for_status()
        answer = response.json()["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise LLMError("The AI provider returned an empty answer.", 502)
        return answer.strip()
    except LLMError:
        raise
    except httpx.TimeoutException as exc:
        raise LLMError("The AI provider timed out. Please try again.", 504) from exc
    except httpx.RequestError as exc:
        raise LLMError("Could not reach the AI provider.", 502) from exc
    except (httpx.HTTPStatusError, KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError("The AI provider returned an invalid response.", 502) from exc
