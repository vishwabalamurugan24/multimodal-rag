"""Small async client for the Google Gemini REST API (generateContent)."""
from __future__ import annotations

import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

GEMINI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiError(Exception):
    """A Gemini call failed. `user_message` is safe to show in the UI."""

    def __init__(self, user_message: str, status_code: int = 502):
        super().__init__(user_message)
        self.user_message = user_message
        self.status_code = status_code


def _friendly_http_error(status: int, api_message: str) -> str:
    text = api_message.lower()
    if status in (400, 401, 403) and ("api key" in text or "api_key" in text or "permission" in text or "credential" in text):
        return "Gemini rejected the API key. Check GEMINI_API_KEY in your .env file."
    if status == 429 or "quota" in text or "rate limit" in text:
        return "Gemini rate limit or quota reached. Wait a moment or check your Gemini plan limits."
    if status == 404 or "not found" in text or "not supported" in text:
        return "The configured Gemini model is not available for this API key. Check GEMINI_MODEL in .env."
    if status == 400:
        return f"Gemini rejected the request: {api_message[:240]}"
    return f"Gemini is unavailable right now (HTTP {status}). Try again shortly."


def extract_candidate_text(payload: dict[str, Any]) -> str:
    """Return the answer text from a Gemini response. Reject empty, blocked and cut-off answers."""
    candidates = payload.get("candidates") or []
    if not candidates:
        block = payload.get("promptFeedback", {}).get("blockReason")
        if block:
            raise GeminiError("Gemini blocked this request because of safety settings.", 422)
        raise GeminiError("Gemini returned an empty response.", 502)

    candidate = candidates[0]
    finish = str(candidate.get("finishReason") or "").strip().upper()
    if finish == "MAX_TOKENS":
        raise GeminiError(
            "Gemini reached its length limit before it could finish the answer. "
            "Nothing was saved. Try a shorter request or a narrower question.",
            502,
        )
    if finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "IMAGE_SAFETY"):
        raise GeminiError("Gemini blocked the response because of safety settings.", 422)
    if finish not in ("", "STOP"):
        raise GeminiError(
            "Gemini stopped before it could finish the answer. Nothing was saved. Try again.",
            502,
        )

    parts_out = candidate.get("content", {}).get("parts", []) or []
    text = "".join(
        part.get("text", "") for part in parts_out if isinstance(part, dict) and not part.get("thought")
    ).strip()
    if not text:
        raise GeminiError("Gemini returned an empty response.", 502)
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
    """Call Gemini generateContent and return the text of the first candidate."""
    if not api_key.strip():
        raise GeminiError("Gemini API key is not configured. Add GEMINI_API_KEY to your .env file.", 503)

    model_name = model.strip()
    if model_name.startswith("models/"):
        model_name = model_name[len("models/"):]
    url = f"{GEMINI_BASE_URL}/{model_name}:generateContent"

    body: dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": max_output_tokens,
        },
    }
    if system_instruction:
        body["system_instruction"] = {"parts": [{"text": system_instruction}]}
    if response_mime_type:
        body["generationConfig"]["responseMimeType"] = response_mime_type

    headers = {"x-goog-api-key": api_key.strip(), "Content-Type": "application/json"}

    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            response = await client.post(url, headers=headers, json=body)
    except httpx.TimeoutException as exc:
        raise GeminiError("Gemini took too long to respond. Try again.", 504) from exc
    except httpx.HTTPError as exc:
        logger.warning("Gemini network error: %s", exc)
        raise GeminiError("Could not reach Gemini. Check your internet connection and try again.", 502) from exc

    if response.status_code >= 400:
        api_message = ""
        try:
            payload = response.json()
            api_message = str(payload.get("error", {}).get("message", ""))
        except ValueError:
            api_message = response.text[:300]
        logger.warning("Gemini error %s: %s", response.status_code, api_message[:500])
        raise GeminiError(_friendly_http_error(response.status_code, api_message), response.status_code if response.status_code in (429, 503) else 502)

    try:
        payload = response.json()
    except ValueError as exc:
        raise GeminiError("Gemini returned an unreadable response.", 502) from exc

    return extract_candidate_text(payload)
