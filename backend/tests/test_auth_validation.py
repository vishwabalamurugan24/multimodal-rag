"""Input validation tests for auth and chat schemas (no database needed)."""
import pytest
from pydantic import ValidationError

from app.models import ChatCreate, MessageCreate, RegisterRequest


def test_register_request_normalises_email_and_name():
    payload = RegisterRequest(name="  Aditi   Sharma ", email=" Aditi@Example.COM ", password="strongpass1")
    assert payload.name == "Aditi Sharma"
    assert payload.email == "aditi@example.com"


def test_register_request_rejects_bad_input():
    with pytest.raises(ValidationError):
        RegisterRequest(name="A", email="a@example.com", password="strongpass1")
    with pytest.raises(ValidationError):
        RegisterRequest(name="Aditi", email="not-an-email", password="strongpass1")
    with pytest.raises(ValidationError):
        RegisterRequest(name="Aditi", email="a@example.com", password="short")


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
