"""Document upload, listing, preview, deletion and summarisation routes."""
from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path

import httpx
from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel

from ..config import get_settings
from ..database import db, utcnow
from ..dependencies import get_current_user
from ..models import DocumentDetail, DocumentOut, MessageResponse
from ..services import chat_service, document_service
from ..services.extraction import ALLOWED_EXTENSIONS, MIME_BY_EXTENSION

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/documents", tags=["Documents"])


def _safe_filename(raw: str | None) -> str:
    name = (raw or "").replace("\\", "/").split("/")[-1].strip()
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"|?*').strip(". ")
    if len(name) > 180:
        suffix = Path(name).suffix[:12]
        name = name[: 180 - len(suffix)] + suffix
    return name


class SupabaseUploadRequest(BaseModel):
    filename: str
    supabase_url: str


@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def upload_document(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile | None = File(default=None),
    user: dict = Depends(get_current_user),
) -> DocumentOut:
    cfg = get_settings()
    max_bytes = cfg.max_upload_mb * 1024 * 1024
    document_id = uuid.uuid4().hex
    cfg.ensure_dirs()

    raw_filename: str | None = None
    supabase_url: str | None = None
    if file is not None:
        raw_filename = file.filename
    else:
        # JSON body: the browser already stored the file in Supabase Storage.
        try:
            payload = SupabaseUploadRequest(**(await request.json()))
        except Exception as exc:
            raise HTTPException(
                status_code=400,
                detail="Send the file as multipart 'file', or send JSON with 'filename' and 'supabase_url'.",
            ) from exc
        raw_filename = payload.filename
        supabase_url = payload.supabase_url.strip()

    filename = _safe_filename(raw_filename)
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
    if file is not None:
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
    else:
        if not supabase_url or not re.match(r"^https?://", supabase_url):
            raise HTTPException(status_code=400, detail="supabase_url must be a valid http(s) URL.")
        try:
            async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
                async with client.stream("GET", supabase_url) as response:
                    if response.status_code != 200:
                        raise HTTPException(
                            status_code=400,
                            detail=f"Could not download the file from storage (HTTP {response.status_code}).",
                        )
                    with temp_path.open("wb") as target:
                        async for chunk in response.aiter_bytes(1024 * 1024):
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
        except Exception as exc:
            temp_path.unlink(missing_ok=True)
            logger.exception("Could not download upload from storage")
            raise HTTPException(
                status_code=400,
                detail="Could not download the file from storage. Check that the Supabase bucket is public.",
            ) from exc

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
