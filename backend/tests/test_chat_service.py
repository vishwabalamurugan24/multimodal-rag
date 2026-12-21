"""Tests for the RAG message flow: failed Gemini calls must not leave orphan messages."""
import asyncio
from types import SimpleNamespace

import pytest

from app.config import settings
from app.database import db, init_db, utcnow
from app.models import MessageCreate
from app.services import chat_service
from app.services.gemini import GeminiError

USER_ID = "user-1"
DOC_ID = "doc-1"
CHAT_ID = "chat-1"


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    init_db()
    now = utcnow()
    with db() as conn:
        conn.execute(
            "INSERT INTO users (id, name, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
            (USER_ID, "Test User", "test@example.com", "hash", now),
        )
        conn.execute(
            "INSERT INTO documents (id, user_id, filename, file_type, size_bytes, status, page_count, "
            "chunk_count, error, metadata_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, 'ready', 2, 1, NULL, '{}', ?, ?)",
            (DOC_ID, USER_ID, "policy.pdf", "pdf", 1234, now, now),
        )
        conn.execute(
            "INSERT INTO chats (id, user_id, title, document_ids_json, created_at, updated_at) "
            "VALUES (?, ?, 'New chat', '[]', ?, ?)",
            (CHAT_ID, USER_ID, now, now),
        )
    return tmp_path


def _fake_retrieval_returning_one_chunk():
    async def fake_retrieve(**kwargs):
        return {
            "chunks": [
                {
                    "id": "chunk-1",
                    "document_id": DOC_ID,
                    "filename": "policy.pdf",
                    "page_number": 1,
                    "chunk_type": "text",
                    "content": "Employees get 20 days of leave each year.",
                    "score": 0.9,
                }
            ],
            "stats": {
                "candidate_documents": 1,
                "selected": 1,
                "documents": [DOC_ID],
                "top_score": 0.9,
            },
        }

    return SimpleNamespace(retrieve=fake_retrieve)


def _message_count(chat_id=CHAT_ID):
    with db() as conn:
        return conn.execute(
            "SELECT COUNT(*) AS n FROM messages WHERE chat_id = ?", (chat_id,)
        ).fetchone()["n"]


def _chat_title(chat_id=CHAT_ID):
    with db() as conn:
        return conn.execute("SELECT title FROM chats WHERE id = ?", (chat_id,)).fetchone()["title"]


def _chat_scope(chat_id=CHAT_ID):
    with db() as conn:
        raw = conn.execute("SELECT document_ids_json FROM chats WHERE id = ?", (chat_id,)).fetchone()[
            "document_ids_json"
        ]
    return chat_service.loads(raw, [])


def _insert_second_ready_document():
    now = utcnow()
    with db() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, filename, file_type, size_bytes, status, page_count, "
            "chunk_count, error, metadata_json, created_at, updated_at) "
            "VALUES ('doc-2', ?, 'handbook.pdf', 'pdf', 4321, 'ready', 1, 1, NULL, '{}', ?, ?)",
            (USER_ID, now, now),
        )


def test_failed_gemini_call_stores_no_orphan_user_message(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    async def failing_generate_answer(question, mode, chunks, style="default", subject="general"):
        raise GeminiError("Gemini is unavailable right now (HTTP 502). Try again shortly.", 502)

    monkeypatch.setattr(chat_service, "generate_answer", failing_generate_answer)

    with pytest.raises(GeminiError):
        asyncio.run(
            chat_service.answer_message(
                USER_ID, CHAT_ID, MessageCreate(content="How many leave days?", mode="qa")
            )
        )

    assert _message_count() == 0
    assert _chat_title() == "New chat"


def test_failed_ai_call_keeps_previous_chat_scope(seeded, monkeypatch):
    _insert_second_ready_document()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    async def failing_generate_answer(question, mode, chunks, style="default", subject="general"):
        raise GeminiError("Groq is unavailable right now (HTTP 502). Try again shortly.", 502)

    monkeypatch.setattr(chat_service, "generate_answer", failing_generate_answer)

    with pytest.raises(GeminiError):
        asyncio.run(
            chat_service.answer_message(
                USER_ID,
                CHAT_ID,
                MessageCreate(content="How many leave days?", mode="qa", document_ids=[DOC_ID]),
            )
        )

    assert _chat_scope() == []
    assert _message_count() == 0


def test_successful_ai_call_persists_new_chat_scope(seeded, monkeypatch):
    _insert_second_ready_document()
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        return {
            "answer": "Employees get 20 days of leave each year [S1].",
            "citations": [],
            "citation_warning": False,
            "model": "llama-3.3-70b-versatile",
        }

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    async def no_follow_ups(question, answer, limit=3):
        return []

    monkeypatch.setattr(chat_service, "suggest_follow_up_questions", no_follow_ups)

    asyncio.run(
        chat_service.answer_message(
            USER_ID,
            CHAT_ID,
            MessageCreate(content="How many leave days?", mode="qa", document_ids=[DOC_ID]),
        )
    )

    assert _chat_scope() == [DOC_ID]


def test_missing_ai_key_stores_no_orphan_user_message(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    with pytest.raises(chat_service.LLMNotConfiguredError):
        asyncio.run(
            chat_service.answer_message(
                USER_ID, CHAT_ID, MessageCreate(content="How many leave days?", mode="qa")
            )
        )

    assert _message_count() == 0
    assert _chat_title() == "New chat"


def test_successful_ai_call_stores_user_and_assistant_messages(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        return {
            "answer": "Employees get 20 days of leave each year [S1].",
            "citations": [
                {
                    "id": "S1",
                    "document_id": DOC_ID,
                    "filename": "policy.pdf",
                    "page_number": 1,
                    "chunk_type": "text",
                    "snippet": chunks[0]["content"],
                    "score": 0.9,
                }
            ],
            "citation_warning": False,
            "model": "gemini-2.5-flash",
        }

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    async def no_follow_ups(question, answer, limit=3):
        return []

    monkeypatch.setattr(chat_service, "suggest_follow_up_questions", no_follow_ups)

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="How many leave days?", mode="qa")
        )
    )

    assert response.user_message.content == "How many leave days?"
    assert response.assistant_message.role == "assistant"
    assert "[S1]" in response.assistant_message.content
    assert _message_count() == 2
    assert _chat_title() == "How many leave days?"
    assert "follow_ups" not in response.assistant_message.meta


def test_answer_message_does_not_call_follow_up_generator(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        return {
            "answer": "Employees get 20 days of leave each year [S1].",
            "citations": [],
            "citation_warning": False,
            "model": "llama-3.3-70b-versatile",
        }

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    async def failing_follow_ups(question, answer, limit=3):
        raise AssertionError("follow-up questions must not run while the answer is saved")

    monkeypatch.setattr(chat_service, "suggest_follow_up_questions", failing_follow_ups)

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="How many leave days?", mode="qa")
        )
    )

    assert response.assistant_message.content == "Employees get 20 days of leave each year [S1]."
    assert "follow_ups" not in response.assistant_message.meta


def test_explain_message_passes_subject_to_answer_generator(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())
    captured = {}

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        captured.update(mode=mode, style=style, subject=subject)
        return {"answer": "x = 2 [S1].", "citations": [], "citation_warning": False, "model": "test-model"}

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="Solve 2x = 4", mode="explain", subject="mathematics")
        )
    )

    assert captured == {"mode": "explain", "style": "default", "subject": "mathematics"}
    assert response.assistant_message.meta["subject"] == "mathematics"


def test_subject_is_ignored_outside_explain_mode(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    monkeypatch.setattr(chat_service, "retrieval_service", _fake_retrieval_returning_one_chunk())
    captured = {}

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        captured.update(mode=mode, subject=subject)
        return {"answer": "Employees get 20 days of leave [S1].", "citations": [], "citation_warning": False, "model": "test-model"}

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="How many leave days?", mode="qa", subject="mathematics")
        )
    )

    assert captured == {"mode": "qa", "subject": "general"}
    assert response.assistant_message.meta["subject"] == "general"


def test_explain_mode_without_documents_uses_general_knowledge(seeded, monkeypatch):
    with db() as conn:
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM documents")
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    captured = {}

    async def working_generate_answer(question, mode, chunks, style="default", subject="general"):
        captured.update(mode=mode, chunks=chunks, subject=subject)
        return {
            "answer": "Step 1: 2x = 4\nStep 2: x = 2",
            "citations": [],
            "citation_warning": False,
            "general_knowledge": True,
            "model": "test-model",
        }

    monkeypatch.setattr(chat_service, "generate_answer", working_generate_answer)

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="Solve 2x = 4", mode="explain", subject="mathematics")
        )
    )

    assert captured == {"mode": "explain", "chunks": [], "subject": "mathematics"}
    assert response.assistant_message.meta["fallback"] is False
    assert response.assistant_message.meta["general_knowledge"] is True
    assert response.assistant_message.meta["citation_warning"] is False
    assert response.assistant_message.meta["subject"] == "mathematics"


def test_explain_mode_without_documents_needs_ai_key(seeded, monkeypatch):
    with db() as conn:
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM documents")
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")

    with pytest.raises(chat_service.LLMNotConfiguredError):
        asyncio.run(
            chat_service.answer_message(
                USER_ID, CHAT_ID, MessageCreate(content="Solve 2x = 4", mode="explain", subject="mathematics")
            )
        )

    assert _message_count() == 0


def test_answer_mode_without_documents_still_uses_fallback(seeded, monkeypatch):
    with db() as conn:
        conn.execute("DELETE FROM chunks")
        conn.execute("DELETE FROM documents")
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    response = asyncio.run(
        chat_service.answer_message(
            USER_ID, CHAT_ID, MessageCreate(content="Solve 2x = 4", mode="qa", subject="mathematics")
        )
    )

    assert response.assistant_message.meta["fallback"] is True
    assert response.assistant_message.meta["fallback_reason"] == "no_documents"
