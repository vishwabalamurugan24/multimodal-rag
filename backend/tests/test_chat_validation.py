"""Input validation tests for chat schemas (no database needed)."""
import pytest
from pydantic import ValidationError

from app.models import ChatCreate, MessageCreate


def test_message_create_rejects_empty_content_and_unknown_mode():
    with pytest.raises(ValidationError):
        MessageCreate(content="   ")
    with pytest.raises(ValidationError):
        MessageCreate(content="Hello", mode="invented-mode")


def test_message_create_accepts_all_supported_modes():
    for mode in ("qa", "summarize", "explain_image", "analyze_table", "interpret_chart", "compare"):
        assert MessageCreate(content="  Question  ", mode=mode).content == "Question"


def test_chat_create_limits_document_scope():
    with pytest.raises(ValidationError):
        ChatCreate(document_ids=[f"doc-{i}" for i in range(51)])
