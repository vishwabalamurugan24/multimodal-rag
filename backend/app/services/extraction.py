"""Document extraction: PyMuPDF text and previews, pdfplumber tables, Tesseract OCR, embedded images."""
from __future__ import annotations

import io
import logging
import re
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
from PIL import Image, UnidentifiedImageError

from ..config import get_settings
from .chunking import clean_text, rows_to_markdown
from .ocr import ocr_image

logger = logging.getLogger(__name__)

PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff", ".tif"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown"}
ALLOWED_EXTENSIONS = sorted(PDF_EXTENSIONS | IMAGE_EXTENSIONS | TEXT_EXTENSIONS)

MIME_BY_EXTENSION = {
    ".pdf": "application/pdf",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".tiff": "image/tiff",
    ".tif": "image/tiff",
    ".txt": "text/plain",
    ".md": "text/markdown",
    ".markdown": "text/markdown",
}

CHART_WORDS = re.compile(r"\b(chart|graph|plot|diagram|flowchart|figure|fig\.?|trend|distribution|axis|axes)\b", re.I)
MIN_EMBEDDED_IMAGE_SIDE = 160
PREVIEW_MAX_WIDTH = 1100


class DocumentExtractionError(Exception):
    """A user-facing extraction failure."""


def _render_pdf_page(page: "fitz.Page", target: Path) -> tuple[int, int]:
    rect = page.rect
    scale = min(2.0, PREVIEW_MAX_WIDTH / max(float(rect.width), 1.0))
    scale = max(0.5, scale)
    pixmap = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    target.parent.mkdir(parents=True, exist_ok=True)
    # Encode JPEG directly from the pixmap. This skips a PNG encode and a PIL re-encode per page.
    target.write_bytes(pixmap.tobytes("jpg", jpg_quality=82))
    return pixmap.width, pixmap.height


def _clean_table_rows(rows: list[list[Any]] | None) -> list[list[str]]:
    cleaned: list[list[str]] = []
    for row in rows or []:
        cells = [re.sub(r"\s+", " ", "" if cell is None else str(cell)).strip()[:500] for cell in (row or [])]
        if any(cells):
            cleaned.append(cells)
    if len(cleaned) < 2:
        return []
    # Discard most layout noise: require at least one row with two filled cells.
    if not any(sum(1 for cell in row if cell) >= 2 for row in cleaned):
        return []
    width = max(len(row) for row in cleaned)
    return [row + [""] * (width - len(row)) for row in cleaned]


def _pdf_tables(pdf_path: Path, page_texts: dict[int, str] | None = None) -> dict[int, list[list[list[str]]]]:
    """Extract tables per 1-based page with pdfplumber. Failures are non-fatal.

    Pages without extractable text are skipped: pdfplumber needs text characters to find
    table cells, so OCR/text extraction already covers those pages. This saves a lot of time
    on large scanned PDFs.
    """
    result: dict[int, list[list[list[str]]]] = defaultdict(list)
    try:
        import pdfplumber

        with pdfplumber.open(str(pdf_path)) as pdf:
            for page_index, page in enumerate(pdf.pages):
                if page_index >= 300:
                    break
                if page_texts is not None and not page_texts.get(page_index + 1, "").strip():
                    continue
                try:
                    raw_tables = page.extract_tables() or []
                except Exception as exc:
                    logger.info("pdfplumber table extraction skipped on page %d: %s", page_index + 1, exc)
                    continue
                for raw in raw_tables:
                    cleaned = _clean_table_rows(raw)
                    if cleaned and len(result[page_index + 1]) < 25:
                        result[page_index + 1].append(cleaned)
    except Exception as exc:
        logger.warning("pdfplumber could not open %s: %s", pdf_path.name, exc)
    return result


def _visual_mime(ext: str) -> str:
    ext = ext.lower()
    if ext in ("jpg", "jpeg"):
        return "image/jpeg"
    if ext == "webp":
        return "image/webp"
    return "image/png"


def _extract_pdf(file_path: Path, doc_id: str) -> dict[str, Any]:
    cfg = get_settings()
    preview_dir = cfg.previews_path / doc_id
    image_dir = cfg.images_path / doc_id
    preview_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    try:
        pdf = fitz.open(str(file_path))
    except Exception as exc:
        raise DocumentExtractionError("The PDF file could not be opened. It may be damaged or not a real PDF.") from exc

    if pdf.needs_pass:
        pdf.close()
        raise DocumentExtractionError("This PDF is password-protected. Remove the password and upload it again.")
    if pdf.page_count == 0:
        pdf.close()
        raise DocumentExtractionError("This PDF has no pages.")
    if pdf.page_count > 500:
        pdf.close()
        raise DocumentExtractionError("This PDF has more than 500 pages. Split it into smaller files and upload again.")

    pdf_path = file_path
    page_texts: dict[int, str] = {}
    for page_index in range(pdf.page_count):
        page_texts[page_index + 1] = clean_text(pdf.load_page(page_index).get_text("text") or "")

    tables_by_page = _pdf_tables(pdf_path, page_texts)
    pages: list[dict[str, Any]] = []
    seen_xrefs: set[int] = set()
    visual_count = 0
    ocr_attempted_pages: list[int] = []
    ocr_jobs: list[tuple[int, int]] = []  # (1-based page number, index in pages)

    try:
        for page_index in range(pdf.page_count):
            page = pdf.load_page(page_index)
            page_number = page_index + 1
            text = page_texts[page_number]

            tables = []
            for table_rows in tables_by_page.get(page_number, []):
                markdown = rows_to_markdown(table_rows)
                if markdown:
                    tables.append({"rows": table_rows, "markdown": markdown})

            preview_rel = f"previews/{doc_id}/page-{page_number}.jpg"
            preview_abs = cfg.data_path / preview_rel
            try:
                width, height = _render_pdf_page(page, preview_abs)
            except Exception as exc:
                logger.warning("Could not render preview for %s page %d: %s", file_path.name, page_number, exc)
                preview_rel = ""
                width = height = None

            table_plain = " ".join(" ".join(" ".join(row) for row in table["rows"]) for table in tables)
            ocr_needed = len(text) + len(table_plain) < cfg.ocr_min_chars
            if ocr_needed:
                ocr_attempted_pages.append(page_number)
                if preview_rel and preview_abs.exists():
                    ocr_jobs.append((page_number, len(pages)))

            images: list[dict[str, Any]] = []
            embedded_on_page = 0
            if visual_count < cfg.max_vision_images:
                for info in page.get_images(full=True):
                    xref = int(info[0])
                    if xref in seen_xrefs:
                        continue
                    seen_xrefs.add(xref)
                    img_width, img_height = int(info[2]), int(info[3])
                    if img_width < MIN_EMBEDDED_IMAGE_SIDE or img_height < MIN_EMBEDDED_IMAGE_SIDE:
                        continue
                    if visual_count >= cfg.max_vision_images:
                        break
                    try:
                        extracted = pdf.extract_image(xref)
                    except Exception as exc:
                        logger.info("Could not extract image xref %s: %s", xref, exc)
                        continue
                    raw_bytes = extracted.get("image") or b""
                    ext = str(extracted.get("ext") or "png").lower()
                    if not raw_bytes:
                        continue
                    try:
                        if ext in ("png", "jpg", "jpeg", "webp"):
                            final_ext = "jpg" if ext == "jpeg" else ext
                            image_bytes = raw_bytes
                        else:
                            with Image.open(io.BytesIO(raw_bytes)) as embedded:
                                buffer = io.BytesIO()
                                embedded.convert("RGB").save(buffer, format="PNG")
                                image_bytes = buffer.getvalue()
                            final_ext = "png"
                    except Exception as exc:
                        logger.info("Could not normalise embedded image xref %s: %s", xref, exc)
                        continue

                    filename = f"img-p{page_number}-{visual_count + 1}.{final_ext}"
                    target = image_dir / filename
                    target.write_bytes(image_bytes)
                    visual_count += 1
                    embedded_on_page += 1
                    images.append(
                        {
                            "path": f"images/{doc_id}/{filename}",
                            "mime": _visual_mime(final_ext),
                            "width": img_width,
                            "height": img_height,
                            "source": "embedded",
                            "vision": None,
                        }
                    )

            # Vector charts (for example matplotlib PDFs) have no embedded raster. Send the page render
            # to the vision model when chart-like words appear and the page has no embedded visual.
            if (
                embedded_on_page == 0
                and visual_count < cfg.max_vision_images
                and preview_rel
                and preview_abs.exists()
                and CHART_WORDS.search(text)
            ):
                visual_count += 1
                images.append(
                    {
                        "path": preview_rel,
                        "mime": "image/jpeg",
                        "width": width or 0,
                        "height": height or 0,
                        "source": "page_render",
                        "vision": None,
                    }
                )

            pages.append(
                {
                    "page_number": page_number,
                    "text": text,
                    "ocr_text": "",
                    "tables": tables,
                    "images": images,
                    "preview_file": preview_rel or None,
                    "width": width,
                    "height": height,
                    "ocr_attempted": ocr_needed,
                }
            )
    finally:
        pdf.close()

    # Run Tesseract in parallel. Each call starts its own Tesseract process, so threads
    # are safe and give a real speed-up on scanned PDFs.
    if ocr_jobs:
        def run_ocr(job: tuple[int, int]) -> tuple[int, str]:
            page_number, page_pos = job
            preview_abs = cfg.previews_path / doc_id / f"page-{page_number}.jpg"
            try:
                with Image.open(preview_abs) as img:
                    return page_pos, clean_text(ocr_image(img))
            except Exception as exc:
                logger.info("OCR source preview unavailable on page %d: %s", page_number, exc)
                return page_pos, ""

        workers = min(4, len(ocr_jobs))
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for page_pos, ocr_text in pool.map(run_ocr, ocr_jobs):
                pages[page_pos]["ocr_text"] = ocr_text

    return {
        "file_type": "pdf",
        "page_count": len(pages),
        "pages": pages,
        "ocr_attempted_pages": ocr_attempted_pages,
        "metadata": {
            "pages": len(pages),
            "ocr_attempted_pages": ocr_attempted_pages,
        },
    }


def _extract_image(file_path: Path, doc_id: str) -> dict[str, Any]:
    cfg = get_settings()
    preview_dir = cfg.previews_path / doc_id
    preview_dir.mkdir(parents=True, exist_ok=True)
    preview_rel = f"previews/{doc_id}/page-1.jpg"
    preview_abs = cfg.data_path / preview_rel

    try:
        with Image.open(file_path) as source:
            source.seek(0)
            work = source.convert("RGB")
            width, height = work.size
            if width < 16 or height < 16:
                raise DocumentExtractionError("This image is too small to process.")
            if max(width, height) > 2400:
                work.thumbnail((2400, 2400), Image.Resampling.LANCZOS)
            work.save(preview_abs, format="JPEG", quality=88, optimize=True)
    except DocumentExtractionError:
        raise
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise DocumentExtractionError("The image file could not be read. Upload a valid PNG, JPG, WEBP, BMP or TIFF image.") from exc

    ocr_text = clean_text(ocr_image(work))
    page = {
        "page_number": 1,
        "text": "",
        "ocr_text": ocr_text,
        "tables": [],
        "images": [
            {
                "path": preview_rel,
                "mime": "image/jpeg",
                "width": width,
                "height": height,
                "source": "upload",
                "vision": None,
            }
        ],
        "preview_file": preview_rel,
        "width": width,
        "height": height,
        "ocr_attempted": True,
    }
    return {
        "file_type": "image",
        "page_count": 1,
        "pages": [page],
        "ocr_attempted_pages": [1],
        "metadata": {"pages": 1, "ocr_attempted_pages": [1]},
    }


def _extract_text_file(file_path: Path) -> dict[str, Any]:
    raw = file_path.read_bytes()
    if len(raw) > 5_000_000:
        raise DocumentExtractionError("This text file is too large. The limit for text files is 5 MB.")
    text = ""
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    page = {
        "page_number": 1,
        "text": clean_text(text),
        "ocr_text": "",
        "tables": [],
        "images": [],
        "preview_file": None,
        "width": None,
        "height": None,
        "ocr_attempted": False,
    }
    return {
        "file_type": "text",
        "page_count": 1,
        "pages": [page],
        "ocr_attempted_pages": [],
        "metadata": {"pages": 1, "ocr_attempted_pages": []},
    }


def extract_document(file_path: Path, ext: str, doc_id: str) -> dict[str, Any]:
    """Extract text, OCR, tables and visual references from a stored upload (blocking, CPU-bound)."""
    ext = ext.lower()
    if ext in PDF_EXTENSIONS:
        return _extract_pdf(file_path, doc_id)
    if ext in IMAGE_EXTENSIONS:
        return _extract_image(file_path, doc_id)
    if ext in TEXT_EXTENSIONS:
        return _extract_text_file(file_path)
    raise DocumentExtractionError(f"Unsupported file type: {ext}")
