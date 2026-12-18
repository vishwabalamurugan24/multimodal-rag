"""Gemini vision analysis for images, diagrams, charts and page renders."""
from __future__ import annotations

import base64
import io
import json
import logging
from typing import Any

from PIL import Image

from ..config import get_settings
from .gemini import GeminiError
from .llm_client import generate_content

logger = logging.getLogger(__name__)

VALID_KINDS = {"chart", "diagram", "table", "photo", "other"}

VISION_SYSTEM_PROMPT = """You are a precise document vision analyst.
Analyse the supplied visual from a document and return ONLY one valid JSON object.
Required schema:
{
  "kind": "chart" | "diagram" | "table" | "photo" | "other",
  "title": "short descriptive title",
  "description": "2-4 sentences explaining what the visual shows",
  "key_insights": ["3-6 concise, specific facts or readings"],
  "extracted_text": "visible labels or text, or an empty string"
}
Rules:
- Report only what is visible. Do not guess or add outside knowledge.
- For charts: state the chart type, axes, series, units, approximate values, trends, comparisons and outliers.
- For diagrams: explain each component and the relationships or flow between them.
- Keep every insight self-contained so it can answer questions without seeing the image."""


def prepare_image_bytes(image_bytes: bytes, mime_type: str, max_side: int = 1600) -> tuple[bytes, str]:
    """Resize large visuals to keep inline Gemini requests small and fast."""
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            img.load()
            width, height = img.size
            needs_resize = max(width, height) > max_side
            if not needs_resize and mime_type in ("image/jpeg", "image/png", "image/webp") and len(image_bytes) <= 3_500_000:
                return image_bytes, mime_type
            work = img.convert("RGB")
            if needs_resize:
                work.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            work.save(buffer, format="JPEG", quality=84, optimize=True)
            return buffer.getvalue(), "image/jpeg"
    except Exception as exc:
        logger.warning("Could not normalise image before vision call: %s", exc)
        return image_bytes, mime_type


def _parse_json_object(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text.lower().startswith("json"):
            text = text[4:]
        text = text.strip()
    try:
        value = json.loads(text)
    except ValueError:
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end <= start:
            raise ValueError("No JSON object in vision response")
        value = json.loads(text[start : end + 1])
    if not isinstance(value, dict):
        raise ValueError("Vision response is not a JSON object")
    return value


def _normalise_analysis(value: dict[str, Any]) -> dict[str, Any]:
    kind = str(value.get("kind", "other")).lower().strip()
    if kind not in VALID_KINDS:
        kind = "other"
    insights_raw = value.get("key_insights") or []
    if isinstance(insights_raw, str):
        insights_raw = [insights_raw]
    insights = [str(item).strip() for item in insights_raw if str(item).strip()][:8]
    return {
        "status": "ok",
        "kind": kind,
        "title": str(value.get("title") or "Visual element").strip()[:160],
        "description": str(value.get("description") or "").strip()[:2500],
        "insights": insights,
        "extracted_text": str(value.get("extracted_text") or "").strip()[:3000],
    }


async def analyze_image(
    image_bytes: bytes,
    mime_type: str,
    *,
    page_context: str = "",
    filename: str = "",
) -> dict[str, Any]:
    """Analyse one visual with Gemini. Returns a status dict; never raises."""
    settings = get_settings()
    if not settings.llm_configured:
        return {
            "status": "unavailable",
            "kind": "other",
            "title": "",
            "description": "",
            "insights": [],
            "extracted_text": "",
            "error": f"{settings.provider_label} API key is not configured.",
        }

    data, final_mime = prepare_image_bytes(image_bytes, mime_type)
    prompt = f"Document: {filename or 'uploaded file'}\nAnalyse this visual and return the JSON object."
    if page_context.strip():
        prompt += f"\n\nSurrounding document text (context only, may be incomplete):\n{page_context.strip()[:1800]}"

    parts = [
        {"text": prompt},
        {"inline_data": {"mime_type": final_mime, "data": base64.b64encode(data).decode("ascii")}},
    ]

    try:
        raw = await generate_content(
            model=settings.vision_model,
            parts=parts,
            system_instruction=VISION_SYSTEM_PROMPT,
            temperature=0.1,
            max_output_tokens=1400,
            response_mime_type="application/json",
            timeout=120.0,
        )
        return _normalise_analysis(_parse_json_object(raw))
    except GeminiError as exc:
        logger.warning("Vision analysis failed: %s", exc.user_message)
        return {
            "status": "error",
            "kind": "other",
            "title": "",
            "description": "",
            "insights": [],
            "extracted_text": "",
            "error": exc.user_message,
        }
    except Exception as exc:
        logger.warning("Vision analysis parse error: %s", exc)
        return {
            "status": "error",
            "kind": "other",
            "title": "",
            "description": "",
            "insights": [],
            "extracted_text": "",
            "error": "The vision model returned an unexpected response.",
        }
