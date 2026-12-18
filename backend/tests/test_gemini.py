"""Unit tests for Gemini response parsing, including cut-off (MAX_TOKENS) answers."""
import pytest

from app.services.gemini import GeminiError, extract_candidate_text


def test_missing_finish_reason_and_lowercase_stop_are_accepted():
    missing = {"candidates": [{"content": {"parts": [{"text": "Answer [S1]"}]}}]}
    assert extract_candidate_text(missing) == "Answer [S1]"
    lowercase = {
        "candidates": [
            {"finishReason": "stop", "content": {"parts": [{"text": "Answer [S2]"}]}}
        ]
    }
    assert extract_candidate_text(lowercase) == "Answer [S2]"


def test_normal_response_returns_text_and_skips_thought_parts():
    payload = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [
                        {"text": "hidden reasoning", "thought": True},
                        {"text": "The policy allows 20 days off [S1]."},
                    ]
                },
            }
        ]
    }
    assert extract_candidate_text(payload) == "The policy allows 20 days off [S1]."


def test_max_tokens_with_partial_text_is_rejected_not_returned():
    payload = {
        "candidates": [
            {
                "finishReason": "MAX_TOKENS",
                "content": {"parts": [{"text": "The report says revenue grew by"}]},
            }
        ]
    }
    with pytest.raises(GeminiError) as exc:
        extract_candidate_text(payload)
    assert exc.value.status_code == 502
    assert "length limit" in exc.value.user_message
    assert "Nothing was saved" in exc.value.user_message


def test_max_tokens_without_text_is_rejected():
    payload = {"candidates": [{"finishReason": "MAX_TOKENS", "content": {"parts": []}}]}
    with pytest.raises(GeminiError) as exc:
        extract_candidate_text(payload)
    assert "length limit" in exc.value.user_message


def test_safety_finish_reason_is_rejected_even_with_text():
    payload = {
        "candidates": [
            {
                "finishReason": "SAFETY",
                "content": {"parts": [{"text": "partial"}]},
            }
        ]
    }
    with pytest.raises(GeminiError) as exc:
        extract_candidate_text(payload)
    assert exc.value.status_code == 422
    assert "safety" in exc.value.user_message.lower()


def test_blocked_prompt_and_empty_candidates_raise_clear_errors():
    with pytest.raises(GeminiError) as blocked:
        extract_candidate_text({"promptFeedback": {"blockReason": "SAFETY"}})
    assert blocked.value.status_code == 422

    with pytest.raises(GeminiError) as empty:
        extract_candidate_text({})
    assert empty.value.status_code == 502
    assert "empty response" in empty.value.user_message.lower()


def test_non_stop_finish_reasons_are_rejected_even_with_partial_text():
    for reason in ("RECITATION", "PROHIBITED_CONTENT", "BLOCKLIST", "OTHER", "MALFORMED_FUNCTION_CALL"):
        payload = {
            "candidates": [
                {
                    "finishReason": reason,
                    "content": {"parts": [{"text": "partial answer"}]},
                }
            ]
        }
        with pytest.raises(GeminiError) as exc:
            extract_candidate_text(payload)
        assert exc.value.status_code in (422, 502)
        assert "Nothing was saved" in exc.value.user_message or "blocked" in exc.value.user_message


def test_empty_text_with_stop_finish_reason_is_rejected():
    payload = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "   "}]}}]}
    with pytest.raises(GeminiError):
        extract_candidate_text(payload)
