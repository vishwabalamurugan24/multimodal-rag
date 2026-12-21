"""Tests for AI search, suggested document questions and answer styles."""
import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.api import chat as chat_api
from app.api import documents as documents_api
from app.config import settings
from app.database import db, init_db, utcnow
from app.models import ChatCreate, MessageCreate, SearchRequest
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


# ── Follow-up questions endpoint ───────────────────────────────────
def _seed_exchange():
    chat = chat_service.create_chat(USER_ID, ChatCreate(title="Leave chat"))
    user_message = chat_service._insert_message(
        chat.id, USER_ID, "user", "How many leave days?", "qa", [], {}
    )
    answer = chat_service._insert_message(
        chat.id, USER_ID, "assistant", "Employees get 20 days [S1].", "qa", [], {"style": "default"}
    )
    return chat.id, user_message.id, answer.id


def _answer_meta(message_id):
    with db() as conn:
        raw = conn.execute("SELECT meta_json FROM messages WHERE id = ?", (message_id,)).fetchone()[
            "meta_json"
        ]
    return json.loads(raw)


def test_follow_ups_route_generates_and_caches_questions(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    chat_id, _, answer_id = _seed_exchange()
    calls = []

    async def fake_follow_ups(question, answer, limit=3):
        calls.append((question, answer))
        return ["When does leave reset?", "Do unused days carry over?"]

    monkeypatch.setattr(chat_service, "suggest_follow_up_questions", fake_follow_ups)

    response = asyncio.run(chat_api.message_follow_ups(chat_id, answer_id, {"id": USER_ID}))
    assert response.questions == ["When does leave reset?", "Do unused days carry over?"]
    assert calls == [("How many leave days?", "Employees get 20 days [S1].")]
    assert _answer_meta(answer_id)["follow_ups"] == response.questions
    assert _answer_meta(answer_id)["style"] == "default"

    again = asyncio.run(chat_api.message_follow_ups(chat_id, answer_id, {"id": USER_ID}))
    assert again.questions == response.questions
    assert len(calls) == 1


def test_follow_ups_route_returns_empty_when_generator_fails(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    chat_id, _, answer_id = _seed_exchange()

    async def failing_follow_ups(question, answer, limit=3):
        return []

    monkeypatch.setattr(chat_service, "suggest_follow_up_questions", failing_follow_ups)

    response = asyncio.run(chat_api.message_follow_ups(chat_id, answer_id, {"id": USER_ID}))
    assert response.questions == []
    assert "follow_ups" not in _answer_meta(answer_id)


def test_follow_ups_route_returns_empty_without_ai_key(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")
    chat_id, _, answer_id = _seed_exchange()

    response = asyncio.run(chat_api.message_follow_ups(chat_id, answer_id, {"id": USER_ID}))
    assert response.questions == []


def test_follow_ups_route_rejects_a_user_message(seeded, monkeypatch):
    chat_id, user_message_id, _ = _seed_exchange()

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(chat_api.message_follow_ups(chat_id, user_message_id, {"id": USER_ID}))

    assert exc_info.value.status_code == 400


def test_follow_ups_route_returns_404_for_unknown_message(seeded):
    chat_id, _, _ = _seed_exchange()

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(chat_api.message_follow_ups(chat_id, "missing-message", {"id": USER_ID}))

    assert exc_info.value.status_code == 404


# ── Key facts, key dates and auto tags ─────────────────────────────
def test_parse_document_insights_cleans_json_response():
    raw = '''```json
    {
      "key_facts": ["Employees get 20 days of leave each year.", "  Employees   get 20 days of leave each year. ", "short", "Unused leave can be carried over to the next year."],
      "key_dates": [{"date": "1 January 2026", "context": "Leave year starts"}, "31 December 2026", {"date": "", "context": "Bad entry"}],
      "tags": ["#HR Policy", "hr policy", "x", "Leave", "Benefits", "Leave", "Payroll", "Onboarding", "Payroll", "Extra", "Extra2"]
    }
    ```'''
    insights = llm.parse_document_insights(raw)
    assert insights["key_facts"] == [
        "Employees get 20 days of leave each year.",
        "Unused leave can be carried over to the next year.",
    ]
    assert insights["key_dates"] == [
        {"date": "1 January 2026", "context": "Leave year starts"},
        {"date": "31 December 2026", "context": ""},
    ]
    assert insights["tags"] == ["hr policy", "leave", "benefits", "payroll", "onboarding", "extra"]


def test_parse_document_insights_handles_bad_input():
    for raw in ("", "no json here", "{not valid json}", '{"key_facts": "not a list"}'):
        insights = llm.parse_document_insights(raw)
        assert insights == {"key_facts": [], "key_dates": [], "tags": []}


def test_extract_document_insights_sends_evidence_and_parses_reply(monkeypatch):
    captured = {}

    async def fake_generate_content(**kwargs):
        captured.update(kwargs)
        return '{"key_facts": ["Employees get 20 days of leave."], "key_dates": [], "tags": ["leave"]}'

    monkeypatch.setattr(llm, "generate_content", fake_generate_content)
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    chunks = [
        {
            "document_id": "",
            "filename": "policy.pdf",
            "page_number": 1,
            "chunk_type": "text",
            "content": "Employees get 20 days of leave each year.",
            "score": 0.0,
        }
    ]
    insights = asyncio.run(llm.extract_document_insights("policy.pdf", chunks))

    assert "policy.pdf" in captured["parts"][0]["text"]
    assert "Employees get 20 days of leave each year." in captured["parts"][0]["text"]
    assert insights["key_facts"] == ["Employees get 20 days of leave."]
    assert insights["tags"] == ["leave"]


def test_extract_document_insights_returns_empty_on_failure(monkeypatch):
    async def failing_generate_content(**kwargs):
        raise RuntimeError("model unavailable")

    monkeypatch.setattr(llm, "generate_content", failing_generate_content)
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")

    insights = asyncio.run(llm.extract_document_insights("policy.pdf", []))
    assert insights == {"key_facts": [], "key_dates": [], "tags": []}
    insights = asyncio.run(
        llm.extract_document_insights(
            "policy.pdf",
            [
                {
                    "document_id": "",
                    "filename": "policy.pdf",
                    "page_number": 1,
                    "chunk_type": "text",
                    "content": "Some text.",
                    "score": 0.0,
                }
            ],
        )
    )
    assert insights == {"key_facts": [], "key_dates": [], "tags": []}


def test_insights_route_generates_and_caches_insights(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "test-key")
    calls = []

    async def fake_extract(filename, chunks):
        calls.append((filename, len(chunks)))
        return {
            "key_facts": ["Employees get 20 days of leave each year."],
            "key_dates": [{"date": "1 January", "context": "Leave year starts"}],
            "tags": ["leave", "hr"],
        }

    monkeypatch.setattr(chat_service, "extract_document_insights", fake_extract)

    response = asyncio.run(documents_api.document_insights(DOC_ID, {"id": USER_ID}))
    assert response.key_facts == ["Employees get 20 days of leave each year."]
    assert response.key_dates[0].date == "1 January"
    assert response.key_dates[0].context == "Leave year starts"
    assert response.tags == ["leave", "hr"]
    assert calls == [("policy.pdf", 1)]
    assert _metadata()["insights"]["tags"] == ["leave", "hr"]

    again = asyncio.run(documents_api.document_insights(DOC_ID, {"id": USER_ID}))
    assert again.tags == ["leave", "hr"]
    assert len(calls) == 1


def test_insights_route_returns_409_for_unready_document(seeded):
    _insert_document("doc-processing", "processing")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(documents_api.document_insights("doc-processing", {"id": USER_ID}))

    assert exc_info.value.status_code == 409


def test_insights_route_returns_404_for_unknown_document(seeded):
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(documents_api.document_insights("missing-doc", {"id": USER_ID}))

    assert exc_info.value.status_code == 404


def test_insights_route_errors_when_llm_key_missing(seeded, monkeypatch):
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "")

    with pytest.raises(llm.LLMNotConfiguredError):
        asyncio.run(documents_api.document_insights(DOC_ID, {"id": USER_ID}))


# ── Explain mode: maths and other subjects ─────────────────────────
def _capture_explain(monkeypatch, raw="Area = 4 x 3 = 12 [S1]."):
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
            "filename": "maths.pdf",
            "page_number": 1,
            "chunk_type": "text",
            "content": "Area of a rectangle = length x width. Example: 4 x 3 = 12.",
            "score": 0.9,
        }
    ]
    return captured, chunks


def test_explain_mode_uses_step_by_step_and_maths_prompt(monkeypatch):
    captured, chunks = _capture_explain(monkeypatch)
    result = asyncio.run(
        llm.generate_answer("Find the area", "explain", chunks, "default", subject="mathematics")
    )

    system_prompt = captured["system_instruction"]
    assert llm.MODE_PROMPTS["explain"] in system_prompt
    assert llm.SUBJECT_PROMPTS["mathematics"] in system_prompt
    assert "Area = 4 x 3 = 12" in result["answer"]


@pytest.mark.parametrize(
    "subject",
    ["physics", "chemistry", "biology", "computer_science", "history", "geography", "economics", "english"],
)
def test_every_subject_has_an_explanation_prompt(monkeypatch, subject):
    captured, chunks = _capture_explain(monkeypatch)
    asyncio.run(llm.generate_answer("Explain this", "explain", chunks, subject=subject))

    assert llm.SUBJECT_PROMPTS[subject]
    assert llm.SUBJECT_PROMPTS[subject] in captured["system_instruction"]


def test_general_subject_adds_no_subject_prompt(monkeypatch):
    captured, chunks = _capture_explain(monkeypatch)
    asyncio.run(llm.generate_answer("Explain this", "explain", chunks, subject="general"))

    system_prompt = captured["system_instruction"]
    assert llm.MODE_PROMPTS["explain"] in system_prompt
    assert llm.SUBJECT_PROMPTS["mathematics"] not in system_prompt


def test_subject_is_ignored_outside_explain_mode(monkeypatch):
    captured, chunks = _capture_explain(monkeypatch)
    asyncio.run(llm.generate_answer("Find the area", "qa", chunks, subject="mathematics"))

    system_prompt = captured["system_instruction"]
    assert llm.MODE_PROMPTS["qa"] in system_prompt
    assert llm.SUBJECT_PROMPTS["mathematics"] not in system_prompt


def test_message_accepts_explain_mode_with_subject():
    message = MessageCreate(content="Solve 2x = 4", mode="explain", subject="mathematics")
    assert message.subject == "mathematics"
    assert MessageCreate(content="Hi").subject == "general"


def test_message_rejects_unknown_subject():
    with pytest.raises(ValidationError):
        MessageCreate(content="Solve 2x = 4", mode="explain", subject="art")


def test_explain_without_evidence_uses_general_knowledge(monkeypatch):
    captured, _ = _capture_explain(
        monkeypatch, raw="NOT_FROM_FILES\nStep 1: 2x = 4\nStep 2: x = 2"
    )
    result = asyncio.run(llm.generate_answer("Solve 2x = 4", "explain", [], subject="mathematics"))

    system_prompt = captured["system_instruction"]
    assert llm.EXPLAIN_SYSTEM_PROMPT in system_prompt
    assert "own knowledge" in system_prompt
    assert llm.SUBJECT_PROMPTS["mathematics"] in system_prompt
    assert "No document evidence is available." in captured["parts"][0]["text"]
    assert result["general_knowledge"] is True
    assert result["citation_warning"] is False
    assert result["citations"] == []
    assert "NOT_FROM_FILES" not in result["answer"]
    assert result["answer"].startswith("Step 1: 2x = 4")


def test_explain_with_marker_and_citation_is_flagged_general_knowledge(monkeypatch):
    captured, chunks = _capture_explain(
        monkeypatch, raw="**NOT_FROM_FILES**\nStep 1: use the formula [S1]."
    )
    result = asyncio.run(llm.generate_answer("Find the area", "explain", chunks, subject="mathematics"))

    assert result["general_knowledge"] is True
    assert "NOT_FROM_FILES" not in result["answer"]
    assert result["answer"].startswith("Step 1: use the formula")


def test_explain_with_citations_is_from_files(monkeypatch):
    _, chunks = _capture_explain(monkeypatch, raw="Step 1: Area = length x width [S1].")
    result = asyncio.run(llm.generate_answer("Find the area", "explain", chunks, subject="mathematics"))

    assert result["general_knowledge"] is False
    assert result["citation_warning"] is False
    assert result["citations"][0]["id"] == "S1"


def test_answer_mode_still_refuses_without_evidence(monkeypatch):
    _, chunks = _capture_explain(monkeypatch, raw="The selected documents do not contain enough information.")
    result = asyncio.run(llm.generate_answer("Solve 2x = 4", "qa", chunks, subject="general"))

    assert result["general_knowledge"] is False
    assert result["citation_warning"] is True
