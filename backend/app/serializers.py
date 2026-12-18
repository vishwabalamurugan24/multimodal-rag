"""Row-to-schema conversion helpers shared by services and API routes."""
from __future__ import annotations

import json
from typing import Any

from .models import ChatOut, Citation, DocumentOut, MessageOut, UserOut


def loads(value: Any, default: Any) -> Any:
    if value is None or value == "":
        return default
    if isinstance(value, (dict, list)):
        return value
    try:
        return json.loads(value)
    except (TypeError, ValueError):
        return default


def row_to_user(row: Any) -> UserOut:
    return UserOut(id=row["id"], name=row["name"], email=row["email"], created_at=row["created_at"])


def row_to_document(row: Any) -> DocumentOut:
    return DocumentOut(
        id=row["id"],
        filename=row["filename"],
        file_type=row["file_type"],
        size_bytes=row["size_bytes"],
        status=row["status"],
        page_count=row["page_count"],
        chunk_count=row["chunk_count"],
        error=row["error"],
        metadata=loads(row["metadata_json"], {}),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def row_to_chat(row: Any) -> ChatOut:
    keys = row.keys() if hasattr(row, "keys") else []
    return ChatOut(
        id=row["id"],
        title=row["title"],
        document_ids=loads(row["document_ids_json"], []),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        message_count=row["message_count"] if "message_count" in keys else 0,
        last_message=row["last_message"] if "last_message" in keys else None,
    )


def row_to_message(row: Any) -> MessageOut:
    citations_raw = loads(row["citations_json"], [])
    citations = []
    for item in citations_raw:
        try:
            citations.append(Citation(**item))
        except Exception:
            continue
    return MessageOut(
        id=row["id"],
        chat_id=row["chat_id"],
        role=row["role"],
        content=row["content"],
        mode=row["mode"],
        citations=citations,
        meta=loads(row["meta_json"], {}),
        created_at=row["created_at"],
    )
