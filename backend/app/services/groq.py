"""Small async client for the Groq API (OpenAI-compatible chat completions)."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from .gemini import GeminiError

logger = logging.getLogger(__name__)

GROQ_CHAT_URL = "https://api.groq.com/openai/v1/chat/completions"


def _friendly_http_error(status: int, api_message: str) -> str:
    text = api_message.lower()
    if status in (400, 401, 403) and any(
        phrase in text for phrase in ("api key", "api_key", "invalid", "authentication", "permission", "credential")
    ):
        return "Groq rejected the API key. Check GROQ_API_KEY in your .env file."
    if status == 429 or "rate limit" in text or "quota" in text:
        return "Groq rate limit reached. Wait a moment and try again."
    if status == 404 or (status == 400 and "model" in text and ("not found" in text or "does not exist" in text or "decommissioned" in text)):
        return "The configured Groq model is not available. Check GROQ_MODEL and GROQ_VISION_MODEL in .env."
    if status == 400:
        return f"Groq rejected the request: {api_message[:240]}"
    return f"Groq is unavailable right now (HTTP {status}). Try again shortly."


def build_messages(parts: list[dict[str, Any]], system_instruction: str | None = None) -> list[dict[str, Any]]:
    """Convert the internal Gemini-style parts list into OpenAI-compatible chat messages."""
    content: list[dict[str, Any]] = []
    has_image = False
    for part in parts:
        if "text" in part:
            content.append({"type": "text", "text": str(part.get("text") or "")})
        elif "inline_data" in part:
            inline = part.get("inline_data") or {}
            mime = inline.get("mime_type") or "image/jpeg"
            data = inline.get("data") or ""
            content.append({"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}})
            has_image = True

    if has_image:
        user_content: Any = content
    else:
        user_content = "\n\n".join(item["text"] for item in content)

    messages: list[dict[str, Any]] = []
    if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
    messages.append({"role": "user", "content": user_content})
    return messages


def extract_chat_completion_text(payload: dict[str, Any]) -> str:
    """Return the answer text from a Groq response. Reject empty, blocked and cut-off answers."""
    choices = payload.get("choices") or []
    if not choices:
        raise GeminiError("Groq returned an empty response.", 502)

    choice = choices[0] or {}
    finish = str(choice.get("finish_reason") or "").strip().lower()
    message = choice.get("message") or {}
    text = str(message.get("content") or "").strip()

    if finish == "length":
        raise GeminiError(
            "Groq reached its length limit before it could finish the answer. "
            "Nothing was saved. Try a shorter request or a narrower question.",
            502,
        )
    if finish == "content_filter":
        raise GeminiError("Groq blocked the response because of safety settings.", 422)
    if finish not in ("", "stop"):
        raise GeminiError("Groq stopped before it could finish the answer. Nothing was saved. Try again.", 502)
    if not text:
        raise GeminiError("Groq returned an empty response.", 502)
    return text


async def generate_content(
    *,
    api_key: str,
    model: str,
    parts: list[dict[str, Any]],
    system_instruction: str | None = None,
    temperature: float = 0.2,
    max_output_tokens: int = 2048,
    response_mime_type: str | None = None,
    timeout: float = 120.0,
) -> str:
    """Call Groq chat completions and return the text of the first choice."""
    if not api_key.strip():
        raise GeminiError("Groq API key is not configured. Add GROQ_API_KEY to your .env file.", 503)

    body: dict[str, Any] = {
        "model": model.strip(),
        "messages": build_messages(parts, system_instruction),
        "temperature": temperature,
        "max_completion_tokens": max_output_tokens,
        "stream": False,
    }
    if response_mime_type:
        body["response_format"] = {"type": "json_object"}

    headers = {
        "Authorization": f"Bearer {api_key.strip()}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(GROQ_CHAT_URL, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise GeminiError("Groq took too long to respond. Try again.", 504) from exc
    except httpx.HTTPError as exc:
        logger.warning("Groq network error: %s", exc)
        raise GeminiError("Could not reach Groq. Check your internet connection and try again.", 502) from exc

    if response.status_code >= 400:
        api_message = ""
        try:
            payload = response.json()
            api_message = str(payload.get("error", {}).get("message", ""))
        except ValueError:
            api_message = response.text[:300]
        logger.warning("Groq error %s: %s", response.status_code, api_message[:500])
        status_code = response.status_code if response.status_code in (429, 503) else 502
        raise GeminiError(_friendly_http_error(response.status_code, api_message), status_code)

    try:
        payload = response.json()
    except ValueError as exc:
        raise GeminiError("Groq returned an unreadable response.", 502) from exc

    return extract_chat_completion_text(payload)
