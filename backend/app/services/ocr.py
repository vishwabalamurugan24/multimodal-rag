"""Tesseract OCR helpers. OCR is optional at runtime and degrades cleanly if the binary is missing."""
from __future__ import annotations

import logging
import shutil
from functools import lru_cache
from pathlib import Path

from PIL import Image

from ..config import settings

logger = logging.getLogger(__name__)

_WINDOWS_CANDIDATES = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)


def resolve_tesseract_cmd() -> str | None:
    """Find the Tesseract executable from settings, PATH or common Windows install paths."""
    configured = settings.tesseract_cmd.strip()
    if configured and Path(configured).exists():
        return configured
    found = shutil.which("tesseract")
    if found:
        return found
    for candidate in _WINDOWS_CANDIDATES:
        if Path(candidate).exists():
            return candidate
    return None


@lru_cache(maxsize=4)
def _version_for(cmd: str) -> bool:
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
        pytesseract.get_tesseract_version()
        return True
    except Exception as exc:  # pragma: no cover - depends on local installation
        logger.info("Tesseract is not usable at %s: %s", cmd, exc)
        return False


def tesseract_available() -> bool:
    cmd = resolve_tesseract_cmd()
    return bool(cmd) and _version_for(cmd)


def ocr_image(image: Image.Image) -> str:
    """Return OCR text for a PIL image, or an empty string when Tesseract is unavailable/fails."""
    cmd = resolve_tesseract_cmd()
    if not cmd:
        logger.info("OCR skipped: Tesseract binary was not found.")
        return ""
    try:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
        rgb = image.convert("RGB") if image.mode not in ("RGB", "L") else image
        text = pytesseract.image_to_string(rgb, config="--oem 3 --psm 3")
        return (text or "").strip()
    except Exception as exc:  # pragma: no cover - depends on local installation
        logger.warning("OCR failed: %s", exc)
        return ""
