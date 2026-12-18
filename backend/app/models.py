"""Pydantic request and response models."""
from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

ChatMode = Literal["qa", "summarize", "explain_image", "analyze_table", "interpret_chart", "compare"]
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


# ── Auth ────────────────────────────────────────────────────────────
class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise ValueError("Name must be at least 2 characters long.")
        return value

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        value = value.strip().lower()
        if not EMAIL_RE.match(value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("password")
    @classmethod
    def password_bytes(cls, value: str) -> str:
        if len(value.encode("utf-8")) > 72:
            raise ValueError("Password is too long.")
        return value


class LoginRequest(BaseModel):
    email: str = Field(min_length=5, max_length=254)
    password: str = Field(min_length=1, max_length=72)

    @field_validator("email")
    @classmethod
    def clean_email(cls, value: str) -> str:
        return value.strip().lower()


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    created_at: str


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ── Documents ───────────────────────────────────────────────────────
class DocumentOut(BaseModel):
    id: str
    filename: str
    file_type: str
    size_bytes: int
    status: str
    page_count: int
    chunk_count: int
    error: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str


class PageOut(BaseModel):
    page_number: int
    text: str = ""
    ocr_text: str = ""
    tables: list[dict[str, Any]] = Field(default_factory=list)
    images: list[dict[str, Any]] = Field(default_factory=list)
    width: int | None = None
    height: int | None = None
    has_preview: bool = False


class DocumentDetail(DocumentOut):
    pages: list[PageOut] = Field(default_factory=list)


# ── Chat ────────────────────────────────────────────────────────────
class Citation(BaseModel):
    id: str
    document_id: str
    filename: str
    page_number: int
    chunk_type: str
    snippet: str
    score: float | None = None


class ChatCreate(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    document_ids: list[str] = Field(default_factory=list, max_length=50)


class ChatUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=120)
    document_ids: list[str] | None = Field(default=None, max_length=50)


class ChatOut(BaseModel):
    id: str
    title: str
    document_ids: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
    message_count: int = 0
    last_message: str | None = None


class MessageOut(BaseModel):
    id: str
    chat_id: str
    role: str
    content: str
    mode: str = "qa"
    citations: list[Citation] = Field(default_factory=list)
    meta: dict[str, Any] = Field(default_factory=dict)
    created_at: str


class ChatDetail(ChatOut):
    messages: list[MessageOut] = Field(default_factory=list)


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    mode: ChatMode = "qa"
    document_ids: list[str] | None = Field(default=None, max_length=50)

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Message cannot be empty.")
        return value


class MessageResponse(BaseModel):
    chat: ChatOut
    user_message: MessageOut
    assistant_message: MessageOut


# ── System ──────────────────────────────────────────────────────────
class SystemStatus(BaseModel):
    app_name: str
    llm_provider: str
    llm_configured: bool
    llm_model: str
    llm_vision_model: str
    llm_key_env: str
    gemini_configured: bool
    gemini_model: str
    gemini_vision_model: str
    embedding_model: str
    embedding_backend: str
    embedding_loaded: bool
    tesseract_available: bool
    tesseract_configured: bool
    docling_available: bool
    docling_enabled: bool
    google_configured: bool
    vector_count: int
    max_upload_mb: int
    supported_extensions: list[str]
