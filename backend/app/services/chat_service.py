"""Chat management and Retrieval-Augmented Generation orchestration."""
from __future__ import annotations

import json
import logging
import re
import uuid
from typing import Any

from ..config import get_settings
from ..database import db, utcnow
from ..models import ChatCreate, ChatUpdate, MessageCreate, MessageResponse, MessageOut, ChatOut
from ..serializers import loads, row_to_chat, row_to_message
from .gemini import GeminiError
from .llm import (
    LLMNotConfiguredError,
    extract_document_insights,
    generate_answer,
    suggest_document_questions,
    suggest_follow_up_questions,
)
from .retrieval import ready_documents, retrieval_service

logger = logging.getLogger(__name__)


class ChatNotFoundError(Exception):
    pass


class ChatError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _owned_chat_row(conn, chat_id: str, user_id: str):
    return conn.execute("SELECT * FROM chats WHERE id = ? AND user_id = ?", (chat_id, user_id)).fetchone()


def _fetch_chat(chat_id: str, user_id: str) -> ChatOut:
    with db() as conn:
        row = conn.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM messages m WHERE m.chat_id = c.id) AS message_count, "
            "(SELECT m.content FROM messages m WHERE m.chat_id = c.id ORDER BY m.created_at DESC, m.rowid DESC LIMIT 1) AS last_message "
            "FROM chats c WHERE c.id = ? AND c.user_id = ?",
            (chat_id, user_id),
        ).fetchone()
    if row is None:
        raise ChatNotFoundError("Chat not found.")
    return row_to_chat(row)


def list_chats(user_id: str) -> list[ChatOut]:
    with db() as conn:
        rows = conn.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM messages m WHERE m.chat_id = c.id) AS message_count, "
            "(SELECT m.content FROM messages m WHERE m.chat_id = c.id ORDER BY m.created_at DESC, m.rowid DESC LIMIT 1) AS last_message "
            "FROM chats c WHERE c.user_id = ? ORDER BY c.updated_at DESC, c.rowid DESC",
            (user_id,),
        ).fetchall()
    return [row_to_chat(row) for row in rows]


def create_chat(user_id: str, payload: ChatCreate) -> ChatOut:
    chat_id = uuid.uuid4().hex
    now = utcnow()
    title = (payload.title or "").strip() or "New chat"
    valid_ids = list(ready_documents(user_id, payload.document_ids).keys()) if payload.document_ids else []
    with db() as conn:
        conn.execute(
            "INSERT INTO chats (id, user_id, title, document_ids_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
            (chat_id, user_id, title[:120], _dumps(valid_ids), now, now),
        )
    return _fetch_chat(chat_id, user_id)


def get_chat_detail(user_id: str, chat_id: str) -> dict[str, Any]:
    chat = _fetch_chat(chat_id, user_id)
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM messages WHERE chat_id = ? AND user_id = ? ORDER BY created_at ASC, rowid ASC",
            (chat_id, user_id),
        ).fetchall()
    detail = chat.model_dump()
    detail["messages"] = [row_to_message(row).model_dump() for row in rows]
    return detail


def update_chat(user_id: str, chat_id: str, payload: ChatUpdate) -> ChatOut:
    with db() as conn:
        row = _owned_chat_row(conn, chat_id, user_id)
        if row is None:
            raise ChatNotFoundError("Chat not found.")
        updates: list[str] = []
        values: list[Any] = []
        if payload.title is not None:
            updates.append("title = ?")
            values.append(payload.title.strip()[:120])
        if payload.document_ids is not None:
            valid_ids = list(ready_documents(user_id, payload.document_ids).keys()) if payload.document_ids else []
            updates.append("document_ids_json = ?")
            values.append(_dumps(valid_ids))
        if updates:
            updates.append("updated_at = ?")
            values.append(utcnow())
            values.extend([chat_id, user_id])
            conn.execute(f"UPDATE chats SET {', '.join(updates)} WHERE id = ? AND user_id = ?", values)
    return _fetch_chat(chat_id, user_id)


def delete_chat(user_id: str, chat_id: str) -> None:
    with db() as conn:
        row = _owned_chat_row(conn, chat_id, user_id)
        if row is None:
            raise ChatNotFoundError("Chat not found.")
        conn.execute("DELETE FROM chats WHERE id = ? AND user_id = ?", (chat_id, user_id))


def _title_from_message(content: str) -> str:
    single_line = re.sub(r"\s+", " ", re.sub(r"[#*`>_]", "", content)).strip()
    if len(single_line) <= 52:
        return single_line or "New chat"
    return single_line[:52].rstrip() + "…"


def _insert_message(
    chat_id: str, user_id: str, role: str, content: str, mode: str, citations: list[dict], meta: dict
) -> MessageOut:
    message_id = uuid.uuid4().hex
    now = utcnow()
    with db() as conn:
        conn.execute(
            "INSERT INTO messages (id, chat_id, user_id, role, content, mode, citations_json, meta_json, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (message_id, chat_id, user_id, role, content, mode, _dumps(citations), _dumps(meta), now),
        )
        conn.execute("UPDATE chats SET updated_at = ? WHERE id = ? AND user_id = ?", (now, chat_id, user_id))
        row = conn.execute("SELECT * FROM messages WHERE id = ?", (message_id,)).fetchone()
    return row_to_message(row)


def _summary_chunks(user_id: str, docs: dict[str, str], max_chunks: int = 20) -> list[dict[str, Any]]:
    """Pick evenly spaced chunks across the scoped documents for document summarisation."""
    cfg = get_settings()
    doc_ids = list(docs.keys())
    if not doc_ids:
        return []
    placeholders = ",".join("?" for _ in doc_ids)
    with db() as conn:
        rows = conn.execute(
            f"SELECT id, document_id, page_number, chunk_index, chunk_type, content FROM chunks "
            f"WHERE user_id = ? AND document_id IN ({placeholders}) ORDER BY document_id, chunk_index",
            (user_id, *doc_ids),
        ).fetchall()
    rows = [dict(row) for row in rows]
    if not rows:
        return []
    non_docling = [row for row in rows if row["chunk_type"] != "docling"]
    if non_docling:
        rows = non_docling
    if len(rows) > max_chunks:
        indices = sorted({round(i * (len(rows) - 1) / (max_chunks - 1)) for i in range(max_chunks)})
        rows = [rows[index] for index in indices]

    selected: list[dict[str, Any]] = []
    used = 0
    for row in rows:
        content = row["content"].strip()
        remaining = cfg.context_char_limit - used
        if remaining < 300:
            break
        if len(content) > remaining:
            content = content[: remaining - 1].rstrip() + "…"
        used += len(content) + 120
        selected.append(
            {
                "id": row["id"],
                "document_id": row["document_id"],
                "filename": docs.get(row["document_id"], "Document"),
                "page_number": int(row["page_number"] or 0),
                "chunk_type": row["chunk_type"],
                "content": content,
                "score": 0.0,
            }
        )
    return selected


def _fallback_text(reason: str, mode: str) -> str:
    if reason == "no_documents":
        return (
            "I could not answer because there are no ready documents in this chat's scope. "
            "Upload a PDF, image or text file, wait until it shows **Ready**, then ask again. "
            "No answer was generated, so nothing is guessed."
        )
    if mode == "summarize":
        return (
            "I could not create a summary because the selected documents do not contain enough readable evidence yet. "
            "Check that the documents finished processing, then try again."
        )
    return (
        "I could not find enough evidence in the selected documents to answer this request. "
        "No answer was generated, so there is no unsupported guess. Try selecting more documents, "
        "uploading the missing source, or rephrasing your question."
    )


async def answer_message(user_id: str, chat_id: str, payload: MessageCreate) -> MessageResponse:
    """Run the full RAG pipeline for one user message and return the stored exchange."""
    cfg = get_settings()
    with db() as conn:
        chat_row = _owned_chat_row(conn, chat_id, user_id)
        if chat_row is None:
            raise ChatNotFoundError("Chat not found.")
        chat_scope: list[str] = loads(chat_row["document_ids_json"], [])
        existing_user_messages = conn.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE chat_id = ? AND role = 'user'", (chat_id,)
        ).fetchone()["n"]

    # A per-message document selection updates the chat scope. [] means "all ready documents".
    # Keep the new scope pending until the call succeeds, so a failed AI call leaves the old scope.
    persisted_scope: list[str] = chat_scope
    pending_scope: list[str] | None = None
    if payload.document_ids is not None:
        new_scope = list(ready_documents(user_id, payload.document_ids).keys()) if payload.document_ids else []
        chat_scope = new_scope
        if new_scope != persisted_scope:
            pending_scope = new_scope

    docs = ready_documents(user_id, chat_scope if chat_scope else None)
    if chat_scope and not docs:
        # Every document selected for this chat was deleted or is no longer ready. Reset the scope
        # to all ready documents instead of leaving the conversation permanently stuck.
        remaining = ready_documents(user_id, None)
        if remaining:
            docs = remaining
            chat_scope = []
            if persisted_scope:
                pending_scope = []

    def persist_scope() -> None:
        nonlocal persisted_scope
        if pending_scope is None:
            return
        with db() as conn:
            conn.execute(
                "UPDATE chats SET document_ids_json = ? WHERE id = ? AND user_id = ?",
                (_dumps(pending_scope), chat_id, user_id),
            )
        persisted_scope = pending_scope

    def ensure_title() -> None:
        if existing_user_messages == 0:
            with db() as conn:
                conn.execute(
                    "UPDATE chats SET title = ? WHERE id = ? AND user_id = ?",
                    (_title_from_message(payload.content), chat_id, user_id),
                )

    def store_user_message() -> MessageOut:
        return _insert_message(chat_id, user_id, "user", payload.content, payload.mode, [], {})

    retrieval_stats: dict[str, Any] = {
        "candidate_documents": len(docs), "selected": 0, "documents": sorted(docs.keys()), "top_score": 0.0,
    }
    chunks: list[dict[str, Any]] = []
    if docs:
        if payload.mode == "summarize":
            chunks = _summary_chunks(user_id, docs)
            retrieval_stats["selected"] = len(chunks)
        else:
            result = await retrieval_service.retrieve(
                user_id=user_id,
                query=payload.content,
                document_ids=list(docs.keys()),
                mode=payload.mode,
            )
            chunks = result["chunks"]
            retrieval_stats = result["stats"]

    def store_fallback(reason: str) -> MessageResponse:
        ensure_title()
        persist_scope()
        user_message = store_user_message()
        meta = {
            "fallback": True,
            "fallback_reason": reason,
            "citation_warning": False,
            "retrieval": retrieval_stats,
        }
        assistant_message = _insert_message(
            chat_id, user_id, "assistant", _fallback_text(reason, payload.mode), payload.mode, [], meta
        )
        return MessageResponse(
            chat=_fetch_chat(chat_id, user_id), user_message=user_message, assistant_message=assistant_message
        )

    # Explain mode can answer from general AI knowledge when there are no documents or no evidence.
    if payload.mode != "explain":
        if not docs:
            return store_fallback("no_documents")
        if not chunks:
            return store_fallback("no_evidence")

    if not cfg.llm_configured:
        raise LLMNotConfiguredError(
            f"{cfg.provider_label} API key is not configured. "
            f"Add {cfg.api_key_env_name} to your .env file and restart the backend."
        )

    # Generate first. If Gemini fails, no user message is stored, so the UI can restore the draft
    # without leaving an orphan question in the chat history.
    # The subject only applies to the Explain mode. Other modes ignore it.
    effective_subject = payload.subject if payload.mode == "explain" else "general"
    result = await generate_answer(
        payload.content, payload.mode, chunks, payload.style, subject=effective_subject
    )
    ensure_title()
    persist_scope()
    user_message = store_user_message()
    # Follow-up questions are generated after the answer is saved, so they never delay the reply.
    general_knowledge = bool(result.get("general_knowledge"))
    meta = {
        "fallback": False,
        "citation_warning": result["citation_warning"] and not general_knowledge,
        "general_knowledge": general_knowledge,
        "retrieval": retrieval_stats,
        "model": result["model"],
        "style": payload.style,
        "subject": effective_subject,
    }
    assistant_message = _insert_message(
        chat_id, user_id, "assistant", result["answer"], payload.mode, result["citations"], meta
    )
    return MessageResponse(
        chat=_fetch_chat(chat_id, user_id), user_message=user_message, assistant_message=assistant_message
    )


async def summarize_document(user_id: str, document_id: str) -> MessageResponse:
    cfg = get_settings()
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, status FROM documents WHERE id = ? AND user_id = ?", (document_id, user_id)
        ).fetchone()
    if row is None:
        raise ChatNotFoundError("Document not found.")
    if row["status"] != "ready":
        raise ChatError("This document is not ready yet. Wait until processing finishes, then try again.", 409)
    if not cfg.llm_configured:
        raise LLMNotConfiguredError(
            f"{cfg.provider_label} API key is not configured. "
            f"Add {cfg.api_key_env_name} to your .env file and restart the backend."
        )
    chat = create_chat(user_id, ChatCreate(title=f"Summary: {row['filename']}"[:120], document_ids=[document_id]))
    try:
        return await answer_message(
            user_id,
            chat.id,
            MessageCreate(content=f"Summarise the document '{row['filename']}' in a structured way.", mode="summarize", document_ids=[document_id]),
        )
    except Exception:
        # Do not leave an empty summary chat behind when Gemini fails.
        try:
            delete_chat(user_id, chat.id)
        except Exception:
            logger.exception("Could not clean up failed summary chat %s", chat.id)
        raise


async def generate_follow_ups(user_id: str, chat_id: str, message_id: str) -> list[str]:
    """Return follow-up questions for a stored assistant message. Cached in the message meta."""
    cfg = get_settings()
    with db() as conn:
        row = conn.execute(
            "SELECT * FROM messages WHERE id = ? AND chat_id = ? AND user_id = ?",
            (message_id, chat_id, user_id),
        ).fetchone()
    if row is None:
        raise ChatNotFoundError("Message not found.")
    if row["role"] != "assistant":
        raise ChatError("Follow-up questions need an assistant message.", 400)
    meta = loads(row["meta_json"], {})
    if not isinstance(meta, dict):
        meta = {}
    cached = meta.get("follow_ups")
    if isinstance(cached, list) and cached:
        return [str(item) for item in cached][:3]
    if not cfg.llm_configured:
        return []
    with db() as conn:
        question_row = conn.execute(
            "SELECT content FROM messages WHERE chat_id = ? AND user_id = ? AND role = 'user' "
            "AND rowid < (SELECT rowid FROM messages WHERE id = ?) ORDER BY rowid DESC LIMIT 1",
            (chat_id, user_id, message_id),
        ).fetchone()
    question = question_row["content"] if question_row else ""
    if not question:
        return []
    follow_ups = await suggest_follow_up_questions(question, row["content"])
    if follow_ups:
        meta["follow_ups"] = follow_ups
        with db() as conn:
            conn.execute(
                "UPDATE messages SET meta_json = ? WHERE id = ? AND chat_id = ? AND user_id = ?",
                (_dumps(meta), message_id, chat_id, user_id),
            )
    return follow_ups


async def document_insights(user_id: str, document_id: str) -> dict[str, Any]:
    """Return key facts, key dates and tags for a ready document. Cached in document metadata."""
    cfg = get_settings()
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, status, metadata_json FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user_id),
        ).fetchone()
    if row is None:
        raise ChatNotFoundError("Document not found.")
    if row["status"] != "ready":
        raise ChatError("This document is not ready yet. Wait until processing finishes, then try again.", 409)
    metadata = loads(row["metadata_json"], {})
    if not isinstance(metadata, dict):
        metadata = {}
    cached = metadata.get("insights")
    if isinstance(cached, dict) and any(cached.get(key) for key in ("key_facts", "key_dates", "tags")):
        return {
            "key_facts": [str(item) for item in (cached.get("key_facts") or [])][:6],
            "key_dates": [item for item in (cached.get("key_dates") or []) if isinstance(item, dict)][:8],
            "tags": [str(item) for item in (cached.get("tags") or [])][:6],
        }
    if not cfg.llm_configured:
        raise LLMNotConfiguredError(
            f"{cfg.provider_label} API key is not configured. "
            f"Add {cfg.api_key_env_name} to your .env file and restart the backend."
        )
    chunks = _summary_chunks(user_id, {document_id: row["filename"]}, max_chunks=8)
    if not chunks:
        return {"key_facts": [], "key_dates": [], "tags": []}
    insights = await extract_document_insights(row["filename"], chunks)
    if any(insights.get(key) for key in ("key_facts", "key_dates", "tags")):
        metadata["insights"] = insights
        with db() as conn:
            conn.execute(
                "UPDATE documents SET metadata_json = ? WHERE id = ? AND user_id = ?",
                (_dumps(metadata), document_id, user_id),
            )
    return insights


async def document_questions(user_id: str, document_id: str) -> list[str]:
    """Return suggested starter questions for a ready document. Cached in document metadata."""
    cfg = get_settings()
    with db() as conn:
        row = conn.execute(
            "SELECT id, filename, status, metadata_json FROM documents WHERE id = ? AND user_id = ?",
            (document_id, user_id),
        ).fetchone()
    if row is None:
        raise ChatNotFoundError("Document not found.")
    if row["status"] != "ready":
        raise ChatError("This document is not ready yet. Wait until processing finishes, then try again.", 409)
    metadata = loads(row["metadata_json"], {})
    cached = metadata.get("suggested_questions") if isinstance(metadata, dict) else None
    if isinstance(cached, list) and cached:
        return [str(item) for item in cached][:4]
    if not cfg.llm_configured:
        raise LLMNotConfiguredError(
            f"{cfg.provider_label} API key is not configured. "
            f"Add {cfg.api_key_env_name} to your .env file and restart the backend."
        )
    chunks = _summary_chunks(user_id, {document_id: row["filename"]}, max_chunks=8)
    if not chunks:
        return []
    questions = await suggest_document_questions(row["filename"], chunks)
    if questions:
        if not isinstance(metadata, dict):
            metadata = {}
        metadata["suggested_questions"] = questions
        with db() as conn:
            conn.execute(
                "UPDATE documents SET metadata_json = ? WHERE id = ? AND user_id = ?",
                (_dumps(metadata), document_id, user_id),
            )
    return questions


__all__ = [
    "ChatError",
    "ChatNotFoundError",
    "GeminiError",
    "LLMNotConfiguredError",
    "answer_message",
    "create_chat",
    "delete_chat",
    "document_insights",
    "document_questions",
    "generate_follow_ups",
    "get_chat_detail",
    "list_chats",
    "summarize_document",
    "update_chat",
]
