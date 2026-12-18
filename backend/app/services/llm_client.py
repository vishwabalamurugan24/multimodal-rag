"""Provider dispatcher for answer and vision model calls (Groq or Gemini)."""
from __future__ import annotations

from typing import Any

from ..config import get_settings
from . import gemini, groq


async def generate_content(
    *,
    model: str,
    parts: list[dict[str, Any]],
    system_instruction: str | None = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    response_mime_type: str | None = None,
    timeout: float = 120.0,
) -> str:
    """Call the configured AI provider with one prompt."""
    settings = get_settings()
    kwargs = {
        "api_key": settings.llm_api_key,
        "model": model,
        "parts": parts,
        "system_instruction": system_instruction,
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
        "response_mime_type": response_mime_type,
        "timeout": timeout,
    }
    if settings.llm_provider_name == "groq":
        return await groq.generate_content(**kwargs)
    return await gemini.generate_content(**kwargs)
