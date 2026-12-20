"""Tests for AI search, suggested document questions and answer styles."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import documents as documents_api
from app.config import settings
from app.database import db, init_db, utcnow
from app.models import SearchRequest
from app.services import chat_service, llm

USER_ID = "user-1"
DOC_ID = "doc-1"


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
            "VALUES (?, ?, ?, ?, ?, 'ready', 1, 1, NULL, '{}', ?, ?)",
            (DOC_ID, USER_ID, "policy.pdf", "pdf", 1234, now, now),
        )
        conn.execute(
            "INSERT INTO chunks (id, document_id, user_id, page_number, chunk_index, chunk_type, "
            "content, metadata_json, created_at) VALUES (?, ?, ?, 1, 0, 'text', ?, '{}', ?)",
            ("chunk-1", DOC_ID, USER_ID, "Employees get 20 days of leave each year.", now),
        )
    return tmp_path


def _insert_document(document_id, status, metadata_json="{}"):
    now = utcnow()
    with db() as conn:
        conn.execute(
            "INSERT INTO documents (id, user_id, filename, file_type, size_bytes, status, page_count, "
            "chunk_count, error, metadata_json, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, 0, NULL, ?, ?, ?)",
            (document_id, USER_ID, "old.pdf", "pdf", 100, status, metadata_json, now, now),
        )


def _metadata(document_id=DOC_ID):
    with db() as conn:
        raw = conn.execute("SELECT metadata_json FROM documents WHERE id = ?", (document_id,)).fetchone()[
            "metadata_json"
        ]
    return json.loads(raw)


# ── AI search endpoint ──────────────────────────────────────────────
def test_search_route_returns_formatted_results(seeded, monkeypatch):
    captured = {}

    async def fake_retrieve(**kwargs):
        captured.update(kwargs)
        return {
            "chunks": [
                {
                    "document_id": DOC_ID,
                    "filename": "policy.pdf",
                    "page_number": 2,
                    "chunk_type": "text",
                    "content": "Leave   policy\n\n  20 days per year " * 30,
                    "score": 0.87654,
                }
            ]
        }

    monkeypatch.setattr(documents_api, "retrieval_service", SimpleNamespace(retrieve=fake_retrieve))

    response = asyncio.run(
        documents_api.search_documents(SearchRequest(query="  leave days  ", limit=3), {"id": USER_ID})
    )

    assert captured["user_id"] == USER_ID
    assert captured["query"] == "leave days"
    assert captured["top_k"] == 3
    assert response.query == "leave days"
    assert len(response.results) == 1
    result = response.results[0]
    assert result.document_id == DOC_ID
    assert result.filename == "policy.pdf"
    assert result.page_number == 2
    assert result.chunk_type == "text"
    assert result.score == 0.8765
    assert "\n" not in result.snippet and "  " not in result.snippet
    assert result.snippet.endswith("…")
    assert len(result.snippet) <= 361


def test_search_route_returns_503_when_retrieval_fails(seeded, monkeypatch):
    async def failing_retrieve(**kwargs):
        raise RuntimeError("index is down")

    monkeypatch.setattr(documents_api, "retrieval_service", SimpleNamespace(retrieve=failing_retrieve))

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(documents_api.search_documents(SearchRequest(query="leave"), {"id": USER_ID}))

    assert exc_info.value.status_code == 503


def test_search_request_rejects_empty_query():
    with pytest.raises(ValidationError):
        SearchRequest(query="   ")


# ── Suggested document questions endpoint ──────────────────────────
def test_questions_route_generates_and_caches_questions(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    calls = []

    async def fake_suggest(filename, chunks, limit=4):
        calls.append((filename, len(chunks), limit))
        return ["How many leave days do employees get?", "When does leave reset?"]

    monkeypatch.setattr(chat_service, "suggest_document_questions", fake_suggest)

    response = asyncio.run(documents_api.document_questions(DOC_ID, {"id": USER_ID}))
    assert response.questions == [
        "How many leave days do employees get?",
        "When does leave reset?",
    ]
    assert calls == [("policy.pdf", 1, 4)]
    assert _metadata()["suggested_questions"] == response.questions

    # Second call uses the cached list and does not call the model again.
    again = asyncio.run(documents_api.document_questions(DOC_ID, {"id": USER_ID}))
    assert again.questions == response.questions
    assert len(calls) == 1


def test_questions_route_does_not_cache_empty_result(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    async def failing_suggest(filename, chunks, limit=4):
        return []

    monkeypatch.setattr(chat_service, "suggest_document_questions", failing_suggest)

    response = asyncio.run(documents_api.document_questions(DOC_ID, {"id": USER_ID}))
    assert response.questions == []
    assert "suggested_questions" not in _metadata()


def test_questions_route_returns_409_for_unready_document(seeded, monkeypatch):
    _insert_document("doc-processing", "processing")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(documents_api.document_questions("doc-processing", {"id": USER_ID}))

    assert exc_info.value.status_code == 409


def test_questions_route_returns_404_for_unknown_document(seeded):
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(documents_api.document_questions("missing-doc", {"id": USER_ID}))

    assert exc_info.value.status_code == 404


def test_questions_route_errors_when_llm_key_missing(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")

    with pytest.raises(llm.LLMNotConfiguredError):
        asyncio.run(documents_api.document_questions(DOC_ID, {"id": USER_ID}))


# ── Answer style prompts ───────────────────────────────────────────
def _capture_generate_answer(monkeypatch, raw="Employees get 20 days of leave [S1]."):
    captured = {}

    async def fake_generate_content(**kwargs):
        captured.update(kwargs)
        return raw

    monkeypatch.setattr(llm, "generate_content", fake_generate_content)
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    chunks = [
        {
            "document_id": DOC_ID,
            "filename": "policy.pdf",
            "page_number": 1,
            "chunk_type": "text",
            "content": "Employees get 20 days of leave each year.",
            "score": 0.9,
        }
    ]

    async def run(style):
        return await llm.generate_answer("How many leave days?", "qa", chunks, style)

    return captured, run


@pytest.mark.parametrize("style", ["short", "simple", "detailed"])
def test_answer_style_instruction_is_sent_to_model(monkeypatch, style):
    captured, run = _capture_generate_answer(monkeypatch)
    result = asyncio.run(run(style))

    assert llm.STYLE_PROMPTS[style] in captured["system_instruction"]
    assert llm.MODE_PROMPTS["qa"] in captured["system_instruction"]
    assert "Employees get 20 days of leave" in result["answer"]


def test_default_answer_style_adds_no_style_instruction(monkeypatch):
    captured, run = _capture_generate_answer(monkeypatch)
    asyncio.run(run("default"))

    system_prompt = captured["system_instruction"]
    assert llm.MODE_PROMPTS["qa"] in system_prompt
    for style in ("short", "simple", "detailed"):
        assert llm.STYLE_PROMPTS[style] not in system_prompt


def test_unknown_answer_style_falls_back_to_default(monkeypatch):
    captured, run = _capture_generate_answer(monkeypatch)
    asyncio.run(run("unknown-style"))

    for style in ("short", "simple", "detailed"):
        assert llm.STYLE_PROMPTS[style] not in captured["system_instruction"]
