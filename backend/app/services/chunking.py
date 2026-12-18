"""Text normalisation, structure-aware chunking and table formatting (pure functions)."""
from __future__ import annotations

import re
from typing import Any

DEFAULT_CHUNK_SIZE = 1000
DEFAULT_OVERLAP = 150

_SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = re.sub(r"[ \t\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split_units(text: str, chunk_size: int) -> list[str]:
    units: list[str] = []
    for paragraph in re.split(r"\n{2,}", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        if len(paragraph) <= chunk_size:
            units.append(paragraph)
            continue
        for sentence in _SENTENCE_SPLIT.split(paragraph):
            sentence = sentence.strip()
            if not sentence:
                continue
            if len(sentence) <= chunk_size:
                units.append(sentence)
            else:
                # Very long unbroken text (for example OCR output or minified content): hard split.
                units.extend(sentence[i : i + chunk_size] for i in range(0, len(sentence), chunk_size))
    return units


def split_text(text: str, chunk_size: int = DEFAULT_CHUNK_SIZE, overlap: int = DEFAULT_OVERLAP) -> list[str]:
    """Split text on paragraph/sentence boundaries with a tail overlap between chunks."""
    text = clean_text(text)
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    units = _split_units(text, chunk_size)
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    def flush() -> None:
        nonlocal current, current_len
        if current:
            chunks.append("\n".join(current).strip())
        current = []
        current_len = 0

    for unit in units:
        addition = len(unit) + (1 if current else 0)
        if current and current_len + addition > chunk_size:
            previous = current
            flush()
            if overlap > 0:
                tail: list[str] = []
                tail_len = 0
                for item in reversed(previous):
                    extra = len(item) + (1 if tail else 0)
                    if tail_len + extra > overlap:
                        break
                    tail.insert(0, item)
                    tail_len += extra
                # Keep the overlap only when the new unit still fits reasonably.
                if tail and tail_len + 1 + len(unit) <= chunk_size + overlap:
                    current = tail
                    current_len = tail_len
        current.append(unit)
        current_len += len(unit) + (1 if len(current) > 1 else 0)

    flush()
    return [chunk for chunk in chunks if chunk]


def rows_to_markdown(rows: list[list[Any]]) -> str:
    """Convert extracted table rows into a Markdown table."""
    cleaned: list[list[str]] = []
    for row in rows or []:
        cells = []
        for cell in row or []:
            value = "" if cell is None else str(cell)
            value = re.sub(r"\s+", " ", value).replace("|", "\\|").strip()
            cells.append(value)
        if any(cells):
            cleaned.append(cells)
    if len(cleaned) < 2:
        return ""
    width = max(len(row) for row in cleaned)
    cleaned = [row + [""] * (width - len(row)) for row in cleaned]
    header, body = cleaned[0], cleaned[1:]
    lines = ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * width) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in body)
    return "\n".join(lines)


def _visual_content(visual: dict[str, Any], page_number: int) -> str:
    vision = visual.get("vision") or {}
    title = vision.get("title") or f"Visual on page {page_number}"
    kind = vision.get("kind") or "other"
    parts = [f"{kind.upper()}: {title}", vision.get("description", "")]
    insights = vision.get("insights") or []
    if insights:
        parts.append("Key insights:\n" + "\n".join(f"- {item}" for item in insights))
    extracted = vision.get("extracted_text", "")
    if extracted:
        parts.append("Visible text:\n" + extracted)
    return "\n".join(part for part in parts if part).strip()


_CHUNK_TYPE_BY_KIND = {
    "chart": "chart",
    "diagram": "diagram",
    "table": "table",
    "photo": "image",
    "other": "image",
}


def build_page_chunks(pages: list[dict[str, Any]], filename: str) -> list[dict[str, Any]]:
    """Build text, OCR, table and visual chunks from extracted pages.

    Each returned chunk: {page_number, chunk_type, content, metadata}.
    """
    chunks: list[dict[str, Any]] = []
    counter = 0

    def add(page_number: int, chunk_type: str, content: str, **metadata: Any) -> None:
        nonlocal counter
        content = content.strip()
        if not content:
            return
        chunks.append(
            {
                "chunk_index": counter,
                "page_number": page_number,
                "chunk_type": chunk_type,
                "content": content,
                "metadata": {"filename": filename, **metadata},
            }
        )
        counter += 1

    for page in pages:
        page_number = int(page["page_number"])
        for part in split_text(page.get("text", "")):
            add(page_number, "text", part)

        ocr_text = page.get("ocr_text", "")
        for part in split_text(ocr_text):
            add(page_number, "ocr", part)

        for table_index, table in enumerate(page.get("tables", []) or []):
            markdown = table.get("markdown") or rows_to_markdown(table.get("rows", []))
            if markdown:
                title = table.get("title") or f"Table {table_index + 1}"
                add(
                    page_number,
                    "table",
                    f"{title} (page {page_number})\n{markdown}",
                    table_index=table_index,
                )

        for visual_index, visual in enumerate(page.get("images", []) or []):
            vision = visual.get("vision") or {}
            if vision.get("status") != "ok":
                continue
            content = _visual_content(visual, page_number)
            if not content:
                continue
            chunk_type = _CHUNK_TYPE_BY_KIND.get(vision.get("kind", "other"), "image")
            add(
                page_number,
                chunk_type,
                content,
                visual_index=visual_index,
                vision_kind=vision.get("kind", "other"),
            )

    return chunks


def build_docling_chunks(markdown: str, filename: str) -> list[dict[str, Any]]:
    """Turn optional Docling Markdown output into document-wide chunks."""
    chunks: list[dict[str, Any]] = []
    for part in split_text(markdown, chunk_size=1400, overlap=180):
        chunks.append(
            {
                "chunk_index": len(chunks),
                "page_number": 0,
                "chunk_type": "docling",
                "content": part,
                "metadata": {"filename": filename, "engine": "docling"},
            }
        )
    return chunks
