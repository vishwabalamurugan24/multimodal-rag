"""Document upload, listing, preview, deletion and summarisation routes."""
from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, UploadFile, status
from fastapi.responses import FileResponse

from ..config import get_settings
from ..database import db, utcnow
from ..dependencies import get_current_user
from ..models import (
    DocumentDetail,
    DocumentInsights,
    DocumentOut,
    MessageResponse,
    SearchRequest,
    SearchResponse,
    SearchResult,
    SuggestedQuestions,
)
from ..services import chat_service, document_service
from ..services.extraction import ALLOWED_EXTENSIONS, MIME_BY_EXTENSION
from ..services.retrieval import retrieval_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])


def _safe_filename(raw: str | None) -> str:
    name = (raw or "").replace("\\", "/").split("/")[-1].strip()
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*').strip(". ")
    if len(name) > 180:
        suffix = Path(name).suffix[:12]
        name = name[: 180 - len(suffix)] + suffix
    return name


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
) -> DocumentOut:
    cfg = get_settings()
    max_bytes = cfg.max_upload_mb * 1024 * 1024
    document_id = uuid.uuid4().hex
    cfg.ensure_dirs()

    filename = _safe_filename(file.filename)
    if not filename:
        raise HTTPException(status_code=400, detail="The file needs a name with a supported extension.")
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{ext or 'unknown'}'. Allowed: {', '.join(ALLOWED_EXTENSIONS)}.",
        )

    final_path = cfg.uploads_path / f"{document_id}{ext}"
    temp_path = cfg.uploads_path / f"{document_id}{ext}.part"

    size = 0
    try:
        with temp_path.open("wb") as target:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File is too large. The limit is {cfg.max_upload_mb} MB.",
                    )
                target.write(chunk)
    except HTTPException:
        temp_path.unlink(missing_ok=True)
        raise
    except OSError as exc:
        temp_path.unlink(missing_ok=True)
        logger.exception("Could not save upload")
        raise HTTPException(status_code=500, detail="The upload could not be saved. Try again.") from exc
    finally:
        await file.close()

    if size == 0:
        temp_path.unlink(missing_ok=True)
        raise HTTPException(status_code=400, detail="The file is empty.")
    temp_path.replace(final_path)

    now = utcnow()
    with db() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, filename, file_type, size_bytes, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'processing', ?, ?)",
            (document_id, user["id"], filename, ext.lstrip("."), size, now, now),
        )

    # Process the file after the response is sent so slow files do not hit proxy timeouts.
    background_tasks.add_task(
        document_service.ingest_document,
        document_id=document_id,
        user_id=user["id"],
        file_path=final_path,
        filename=filename,
        ext=ext,
    )
    document = document_service.get_document(document_id, user["id"])
    if document is None:
        raise HTTPException(status_code=500, detail="The uploaded document could not be loaded.")
    return DocumentOut(**document)


@router.get("", response_model=list[DocumentOut])
def list_documents(user: dict = Depends(get_current_user)) -> list[DocumentOut]:
    return [DocumentOut(**item) for item in document_service.list_documents(user["id"])]


@router.post("/search", response_model=SearchResponse)
async def search_documents(payload: SearchRequest, user: dict = Depends(get_current_user)) -> SearchResponse:
    """Search inside all ready documents and return the best matching pages."""
    try:
        result = await retrieval_service.retrieve(
            user_id=user["id"], query=payload.query, top_k=payload.limit
        )
    except Exception as exc:
        logger.warning("Search failed: %s", exc)
        raise HTTPException(status_code=503, detail="Search is not available right now. Try again.") from exc
    results: list[SearchResult] = []
    for chunk in result.get("chunks", []):
        snippet = re.sub(r"\s+", " ", chunk.get("content", "")).strip()
        results.append(
            SearchResult(
                document_id=chunk["document_id"],
                filename=chunk.get("filename", "Document"),
                page_number=int(chunk.get("page_number") or 0),
                chunk_type=chunk.get("chunk_type", "text"),
                snippet=snippet[:360] + ("…" if len(snippet) > 360 else ""),
                score=round(float(chunk.get("score", 0.0)), 4),
            )
        )
    return SearchResponse(query=payload.query, results=results)


@router.get("/{document_id}/insights", response_model=DocumentInsights)
async def document_insights(document_id: str, user: dict = Depends(get_current_user)) -> DocumentInsights:
    try:
        insights = await chat_service.document_insights(user["id"], document_id)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return DocumentInsights(**insights)


@router.get("/{document_id}/questions", response_model=SuggestedQuestions)
async def document_questions(document_id: str, user: dict = Depends(get_current_user)) -> SuggestedQuestions:
    try:
        questions = await chat_service.document_questions(user["id"], document_id)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    return SuggestedQuestions(questions=questions)


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: str, user: dict = Depends(get_current_user)) -> DocumentDetail:
    detail = document_service.get_document_detail(document_id, user["id"])
    if detail is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return DocumentDetail(**detail)


@router.get("/{document_id}/preview")
def get_preview(
    document_id: str,
    page: int = Query(default=1, ge=1, le=500),
    user: dict = Depends(get_current_user),
) -> FileResponse:
    document = document_service.get_document(document_id, user["id"])
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = document_service.get_preview_path(document_id, user["id"], page)
    if path is None:
        raise HTTPException(status_code=404, detail="No preview image exists for this page.")
    media_type = MIME_BY_EXTENSION.get(path.suffix.lower(), "image/jpeg")
    return FileResponse(path, media_type=media_type, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/{document_id}")
def delete_document(document_id: str, user: dict = Depends(get_current_user)) -> dict:
    if not document_service.delete_document(document_id, user["id"]):
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"deleted": True, "id": document_id}


@router.post("/{document_id}/summary", response_model=MessageResponse)
async def summarize_document(document_id: str, user: dict = Depends(get_current_user)) -> MessageResponse:
    try:
        return await chat_service.summarize_document(user["id"], document_id)
    except chat_service.ChatNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except chat_service.ChatError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
