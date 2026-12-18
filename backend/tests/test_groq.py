"""Unit tests for the Groq client: message conversion, response parsing and provider selection."""
import asyncio

import pytest

from app.config import settings
from app.services import llm_client
from app.services.gemini import GeminiError
from app.services.groq import build_messages, extract_chat_completion_text


def test_build_messages_text_only_uses_string_content_and_system_prompt():
    messages = build_messages([{"text": "Answer from evidence."}], "You are a careful assistant.")
    assert messages == [
        {"role": "system", "content": "You are a careful assistant."},
        {"role": "user", "content": "Answer from evidence."},
    ]


def test_build_messages_with_image_uses_image_url_data_uri():
    messages = build_messages(
        [
            {"text": "Describe this chart."},
            {"inline_data": {"mime_type": "image/jpeg", "data": "QUJD"}},
        ]
    )
    assert len(messages) == 1
    content = messages[0]["content"]
    assert content[0] == {"type": "text", "text": "Describe this chart."}
    assert content[1]["type"] == "image_url"
    assert content[1]["image_url"]["url"] == "data:image/jpeg;base64,QUJD"


def test_extract_chat_completion_text_accepts_empty_or_uppercase_stop_finish_reason():
    missing = {"choices": [{"message": {"content": "Answer [S1]"}}]}
    assert extract_chat_completion_text(missing) == "Answer [S1]"
    uppercase = {
        "choices": [
            {"finish_reason": "STOP", "message": {"content": "Answer [S2]"}}
        ]
    }
    assert extract_chat_completion_text(uppercase) == "Answer [S2]"


def test_extract_chat_completion_text_returns_stopped_answer():
    payload = {
        "choices": [
            {
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": "Employees get 20 days off [S1]."},
            }
        ]
    }
    assert extract_chat_completion_text(payload) == "Employees get 20 days off [S1]."


def test_extract_chat_completion_text_rejects_length_cut_off_with_partial_text():
    payload = {
        "choices": [
            {
                "finish_reason": "length",
                "message": {"role": "assistant", "content": "The report says revenue grew by"},
            }
        ]
    }
    with pytest.raises(GeminiError) as exc:
        extract_chat_completion_text(payload)
    assert exc.value.status_code == 502
    assert "length limit" in exc.value.user_message
    assert "Nothing was saved" in exc.value.user_message


def test_extract_chat_completion_text_rejects_filtered_and_unexpected_finish_reasons():
    filtered = {
        "choices": [
            {"finish_reason": "content_filter", "message": {"content": "blocked"}}
        ]
    }
    with pytest.raises(GeminiError) as exc:
        extract_chat_completion_text(filtered)
    assert exc.value.status_code == 422

    other = {
        "choices": [
            {"finish_reason": "tool_calls", "message": {"content": "partial"}}
        ]
    }
    with pytest.raises(GeminiError):
        extract_chat_completion_text(other)


def test_extract_chat_completion_text_rejects_empty_response():
    with pytest.raises(GeminiError):
        extract_chat_completion_text({})
    with pytest.raises(GeminiError):
        extract_chat_completion_text({"choices": [{"finish_reason": "stop", "message": {"content": "  "}}]})


def test_provider_dispatcher_uses_groq_by_default_and_gemini_when_selected(monkeypatch):
    calls = []

    async def fake_groq(**kwargs):
        calls.append(("groq", kwargs))
        return "groq answer"

    async def fake_gemini(**kwargs):
        calls.append(("gemini", kwargs))
        return "gemini answer"

    monkeypatch.setattr(llm_client.groq, "generate_content", fake_groq)
    monkeypatch.setattr(llm_client.gemini, "generate_content", fake_gemini)
    monkeypatch.setattr(settings, "llm_provider", "groq")
    monkeypatch.setattr(settings, "groq_api_key", "gsk-test")
    monkeypatch.setattr(settings, "groq_model", "groq-model")

    result = asyncio.run(
        llm_client.generate_content(model=settings.llm_model, parts=[{"text": "hello"}])
    )
    assert result == "groq answer"
    assert calls[-1][0] == "groq"
    assert calls[-1][1]["api_key"] == "gsk-test"
    assert calls[-1][1]["model"] == "groq-model"

    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "gemini_api_key", "gem-test")
    monkeypatch.setattr(settings, "gemini_model", "gemini-model")

    result = asyncio.run(
        llm_client.generate_content(model=settings.llm_model, parts=[{"text": "hello"}])
    )
    assert result == "gemini answer"
    assert calls[-1][0] == "gemini"
    assert calls[-1][1]["api_key"] == "gem-test"
    assert calls[-1][1]["model"] == "gemini-model"
