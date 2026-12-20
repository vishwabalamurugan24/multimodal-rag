"""Document ingestion orchestration: extract -> analyse visuals -> chunk -> embed -> store."""
from __future__ import annotations

import asyncio
import logging
import shutil
import uuid
from collections import Counter
from pathlib import Path
from typing import Any

from ..config import get_settings
from ..database import db, utcnow
from ..serializers import loads, row_to_document
from .chunking import build_docling_chunks, build_page_chunks
from .docling_extractor import run_docling
from .embeddings import EmbeddingError, embedding_service
from .extraction import (
    IMAGE_EXTENSIONS,
    PDF_EXTENSIONS,
    DocumentExtractionError,
    extract_document,
)
from .llm import extract_document_insights
from .ocr import tesseract_available
from .vector_store import VectorStoreError, vector_store
from .vision import analyze_image

logger = logging.getLogger(__name__)

# How many vision calls can run at the same time during ingestion.
VISION_CONCURRENCY = 4


def get_document_row(document_id: str, user_id: str):
    with db() as conn:
        return conn.execute(
            "SELECT * FROM documents WHERE id = ? AND user_id = ?", (document_id, user_id)
        ).fetchone()


def get_document(document_id: str, user_id: str) -> dict[str, Any] | None:
    row = get_document_row(document_id, user_id)
    return row_to_document(row).model_dump() if row is not None else None


def _update_status(document_id: str, user_id: str, status: str, **fields: Any) -> None:
    now = utcnow()
    columns = ["status = ?", "updated_at = ?"]
    values: list[Any] = [status, now]
    for key, value in fields.items():
        columns.append(f"{key} = ?")
        values.append(value)
    values.extend([document_id, user_id])
    with db() as conn:
        conn.execute(f"UPDATE documents SET {', '.join(columns)} WHERE id = ? AND user_id = ?", values)


def _cleanup_partial(document_id: str, user_id: str) -> None:
    vector_store.delete_document(user_id, document_id)
    with db() as conn:
        conn.execute("DELETE FROM chunks WHERE document_id = ? AND user_id = ?", (document_id, user_id))
        conn.execute("DELETE FROM pages WHERE document_id = ?", (document_id,))


def recover_interrupted_ingestion() -> int:
    """Mark documents left in 'processing' by an interrupted run as failed."""
    with db() as conn:
        rows = conn.execute("SELECT id, user_id FROM documents WHERE status = 'processing'").fetchall()
    recovered = 0
    for row in rows:
        document_id = row["id"]
        user_id = row["user_id"]
        try:
            _cleanup_partial(document_id, user_id)
        except Exception:
            logger.exception("Cleanup failed for interrupted document %s", document_id)
        try:
            _update_status(
                document_id, user_id, "failed",
                error="Processing was interrupted by a server restart.", page_count=0, chunk_count=0,
            )
            recovered += 1
        except Exception:
            logger.exception("Could not mark interrupted document %s as failed", document_id)
    if recovered:
        logger.warning("Recovered %d interrupted document(s) as failed.", recovered)
    return recovered


async def ingest_document(
    *, document_id: str, user_id: str, file_path: Path, filename: str, ext: str
) -> None:
    """Process an uploaded file. On failure the document row is kept with status='failed'."""
    cfg = get_settings()
    ext = ext.lower()
    try:
        _update_status(document_id, user_id, "processing", error=None)

        extraction = await asyncio.to_thread(extract_document, file_path, ext, document_id)
        pages: list[dict[str, Any]] = extraction["pages"]

        # ── Multimodal understanding: AI vision for every extracted visual ──
        # Run vision calls in parallel so PDFs with many figures do not wait one by one.
        vision_status: Counter[str] = Counter()
        vision_kinds: Counter[str] = Counter()
        visual_total = 0
        semaphore = asyncio.Semaphore(VISION_CONCURRENCY)

        async def analyse_visual(visual: dict[str, Any], context: str) -> dict[str, Any]:
            visual_path = cfg.data_path / visual["path"]
            try:
                image_bytes = await asyncio.to_thread(visual_path.read_bytes)
            except OSError as exc:
                logger.warning("Visual file missing during ingestion: %s", exc)
                return {
                    "status": "error", "kind": "other", "title": "", "description": "",
                    "insights": [], "extracted_text": "", "error": "Visual file was not readable.",
                }
            async with semaphore:
                return await analyze_image(
                    image_bytes, visual["mime"], page_context=context, filename=filename
                )

        pending_visuals: list[tuple[dict[str, Any], asyncio.Task[dict[str, Any]]]] = []
        for page in pages:
            context = page.get("text") or page.get("ocr_text") or ""
            for visual in page.get("images", []):
                visual_total += 1
                pending_visuals.append((visual, asyncio.create_task(analyse_visual(visual, context))))

        for visual, task in pending_visuals:
            visual["vision"] = await task
            analysis = visual["vision"]
            vision_status[analysis.get("status", "error")] += 1
            if analysis.get("status") == "ok":
                vision_kinds[analysis.get("kind", "other")] += 1
            visual["vision_kind"] = analysis.get("kind", "other")

        # ── Optional Docling pass for PDFs ──
        docling_text, docling_error = "", None
        if ext in PDF_EXTENSIONS:
            docling_text, docling_error = await asyncio.to_thread(run_docling, file_path)

        # ── Chunking ──
        chunks = build_page_chunks(pages, filename)
        if docling_text.strip():
            offset = len(chunks)
            for docling_chunk in build_docling_chunks(docling_text, filename):
                docling_chunk["chunk_index"] = offset + docling_chunk["chunk_index"]
                chunks.append(docling_chunk)

        if not chunks:
            ocr_attempted = extraction.get("ocr_attempted_pages") or []
            if ocr_attempted and not tesseract_available():
                raise DocumentExtractionError(
                    "No readable text was found. This looks like a scanned document, but Tesseract OCR is not installed. "
                    "Install Tesseract (see README) and upload again."
                )
            if ext in IMAGE_EXTENSIONS or ext in PDF_EXTENSIONS:
                raise DocumentExtractionError(
                    "No readable content was found in this file. If it contains only images or scans, check OCR "
                    f"and set {cfg.api_key_env_name} so visuals can be analysed."
                )
            raise DocumentExtractionError("No readable content was found in this file.")

        # ── AI insights (facts, dates, tags) run with embeddings, not before them ──
        insight_chunks = _pick_insight_chunks(chunks, filename)
        insights_task = asyncio.create_task(extract_document_insights(filename, insight_chunks))

        # ── Embeddings (local Sentence Transformers) ──
        contents = [chunk["content"] for chunk in chunks]
        vectors = await asyncio.to_thread(embedding_service.embed_documents, contents)
        try:
            insights = await insights_task
        except Exception:
            logger.exception("Could not extract insights for document %s", document_id)
            insights = {"key_facts": [], "key_dates": [], "tags": []}

        chunk_ids = [uuid.uuid4().hex for _ in chunks]
        now = utcnow()

        # ── Persist pages + chunks, then vectors ──
        with db() as conn:
            for page in pages:
                public_images = []
                for visual in page.get("images", []):
                    public_images.append(
                        {
                            "mime": visual.get("mime", "image/jpeg"),
                            "width": visual.get("width", 0),
                            "height": visual.get("height", 0),
                            "source": visual.get("source", "embedded"),
                            "vision": visual.get("vision"),
                        }
                    )
                conn.execute(
                    "INSERT INTO pages (document_id, page_number, text, ocr_text, vision_json, tables_json, "
                    "images_json, preview_file, width, height) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        document_id,
                        page["page_number"],
                        page.get("text", ""),
                        page.get("ocr_text", ""),
                        _dumps(public_images),
                        _dumps(page.get("tables", [])),
                        _dumps(public_images),
                        page.get("preview_file"),
                        page.get("width"),
                        page.get("height"),
                    ),
                )
            for chunk_id, chunk in zip(chunk_ids, chunks):
                conn.execute(
                    "INSERT INTO chunks (id, document_id, user_id, page_number, chunk_index, chunk_type, content, "
                    "metadata_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        chunk_id,
                        document_id,
                        user_id,
                        chunk["page_number"],
                        chunk["chunk_index"],
                        chunk["chunk_type"],
                        chunk["content"],
                        _dumps(chunk.get("metadata", {})),
                        now,
                    ),
                )

        try:
            await asyncio.to_thread(
                vector_store.upsert,
                ids=chunk_ids,
                embeddings=vectors,
                documents=contents,
                metadatas=[
                    {
                        "user_id": user_id,
                        "document_id": document_id,
                        "filename": filename,
                        "page_number": int(chunk["page_number"]),
                        "chunk_index": int(chunk["chunk_index"]),
                        "chunk_type": chunk["chunk_type"],
                    }
                    for chunk in chunks
                ],
            )
        except VectorStoreError:
            _cleanup_partial(document_id, user_id)
            raise

        tables_total = sum(len(page.get("tables", [])) for page in pages)
        ocr_pages = [page["page_number"] for page in pages if page.get("ocr_text")]
        ocr_attempted = extraction.get("ocr_attempted_pages") or []
        chunk_types = Counter(chunk["chunk_type"] for chunk in chunks)
        metadata = {
            "file_type": extraction["file_type"],
            "pipeline": {
                "pymupdf": bool(ext in PDF_EXTENSIONS),
                "pdfplumber": bool(ext in PDF_EXTENSIONS),
                "tesseract_ocr": bool(ocr_pages),
                "docling": bool(docling_text.strip()),
                "gemini_vision": vision_status.get("ok", 0) > 0,
            },
            "ocr_pages": ocr_pages,
            "ocr_attempted_pages": ocr_attempted,
            "tesseract_available": tesseract_available(),
            "tables": tables_total,
            "visuals": {
                "total": visual_total,
                "analysed": vision_status.get("ok", 0),
                "unavailable": vision_status.get("unavailable", 0),
                "errors": vision_status.get("error", 0),
                "kinds": dict(vision_kinds),
            },
            "vision_status": "ok" if vision_status.get("ok", 0) > 0 else (
                "unavailable" if visual_total and vision_status.get("unavailable", 0) else (
                    "error" if visual_total else "not_needed"
                )
            ),
            "chunk_types": dict(chunk_types),
            "embedding_model": cfg.embedding_model,
            "docling_error": docling_error,
            "insights": insights,
        }
        _update_status(
            document_id,
            user_id,
            "ready",
            page_count=len(pages),
            chunk_count=len(chunks),
            metadata_json=_dumps(metadata),
            error=None,
        )
        logger.info(
            "Ingested %s (%s): %d pages, %d chunks, %d visuals analysed",
            filename, document_id, len(pages), len(chunks), vision_status.get("ok", 0),
        )
    except Exception as exc:
        if isinstance(exc, (DocumentExtractionError, EmbeddingError, VectorStoreError)):
            message = str(exc)
        else:
            logger.exception("Unexpected ingestion failure for document %s", document_id)
            message = "Document processing failed unexpectedly. Check the backend log for details."
        logger.warning("Ingestion failed for %s: %s", filename, message)
        try:
            _cleanup_partial(document_id, user_id)
        except Exception:
            logger.exception("Cleanup failed for document %s", document_id)
        _update_status(document_id, user_id, "failed", error=message[:600], page_count=0, chunk_count=0)


def _dumps(value: Any) -> str:
    import json

    return json.dumps(value, ensure_ascii=False)


def _pick_insight_chunks(
    chunks: list[dict[str, Any]], filename: str, max_chunks: int = 8
) -> list[dict[str, Any]]:
    """Pick evenly spaced chunks across the document for AI insight extraction."""
    if not chunks:
        return []
    selected = chunks
    if len(selected) > max_chunks:
        indices = sorted({round(i * (len(selected) - 1) / (max_chunks - 1)) for i in range(max_chunks)})
        selected = [selected[index] for index in indices]
    return [
        {
            "document_id": "",
            "filename": filename,
            "page_number": int(chunk.get("page_number") or 0),
            "chunk_type": chunk.get("chunk_type", "text"),
            "content": chunk.get("content", ""),
            "score": 0.0,
        }
        for chunk in selected
    ]


def delete_document(document_id: str, user_id: str) -> bool:
    """Delete a user's document, its vectors, DB rows and stored files."""
    row = get_document_row(document_id, user_id)
    if row is None:
        return False
    cfg = get_settings()
    vector_store.delete_document(user_id, document_id)
    with db() as conn:
        conn.execute("DELETE FROM documents WHERE id = ? AND user_id = ?", (document_id, user_id))
    for path in cfg.uploads_path.glob(f"{document_id}.*"):
        try:
            path.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not remove upload %s: %s", path, exc)
    for directory in (cfg.previews_path / document_id, cfg.images_path / document_id):
        try:
            if directory.exists():
                shutil.rmtree(directory, ignore_errors=True)
        except OSError as exc:
            logger.warning("Could not remove directory %s: %s", directory, exc)
    return True


def list_documents(user_id: str) -> list[dict[str, Any]]:
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM documents WHERE user_id = ? ORDER BY created_at DESC, rowid DESC", (user_id,)
        ).fetchall()
    return [row_to_document(row).model_dump() for row in rows]


def get_document_detail(document_id: str, user_id: str) -> dict[str, Any] | None:
    row = get_document_row(document_id, user_id)
    if row is None:
        return None
    detail = row_to_document(row).model_dump()
    with db() as conn:
        page_rows = conn.execute(
            "SELECT * FROM pages WHERE document_id = ? ORDER BY page_number", (document_id,)
        ).fetchall()
    pages = []
    for page_row in page_rows:
        pages.append(
            {
                "page_number": page_row["page_number"],
                "text": page_row["text"],
                "ocr_text": page_row["ocr_text"],
                "tables": loads(page_row["tables_json"], []),
                "images": loads(page_row["images_json"], []),
                "width": page_row["width"],
                "height": page_row["height"],
                "has_preview": bool(page_row["preview_file"]),
            }
        )
    detail["pages"] = pages
    return detail


def get_preview_path(document_id: str, user_id: str, page_number: int) -> Path | None:
    row = get_document_row(document_id, user_id)
    if row is None:
        return None
    with db() as conn:
        page_row = conn.execute(
            "SELECT preview_file FROM pages WHERE document_id = ? AND page_number = ?",
            (document_id, page_number),
        ).fetchone()
    if page_row is None or not page_row["preview_file"]:
        return None
    cfg = get_settings()
    path = (cfg.data_path / page_row["preview_file"]).resolve()
    try:
        path.relative_to(cfg.data_path.resolve())
    except ValueError:
        return None
    return path if path.exists() else None
