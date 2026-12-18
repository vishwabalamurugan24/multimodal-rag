"""Optional Docling enrichment (layout-aware Markdown conversion)."""
from __future__ import annotations

import logging
from pathlib import Path

from ..config import settings

logger = logging.getLogger(__name__)


def run_docling(file_path: Path) -> tuple[str, str | None]:
    """Return (markdown, error). Docling is optional and is never required for core ingestion."""
    if not settings.enable_docling:
        return "", None
    try:
        from docling.document_converter import DocumentConverter
    except Exception as exc:
        logger.info("Docling is enabled but not importable: %s", exc)
        return "", "Docling is enabled but not installed. Run: pip install -r backend/requirements-docling.txt"

    try:
        converter = DocumentConverter()
        result = converter.convert(str(file_path))
        markdown = result.document.export_to_markdown() or ""
        return markdown, None
    except Exception as exc:
        logger.warning("Docling conversion failed for %s: %s", file_path.name, exc)
        return "", f"Docling conversion failed: {str(exc)[:200]}"
