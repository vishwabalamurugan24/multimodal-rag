"""Application settings loaded from environment / .env files."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(BACKEND_DIR / ".env"), str(ROOT_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Multimodal RAG"
    api_prefix: str = "/api"
    debug: bool = False
    log_level: str = "INFO"

    # AI provider: "groq" (default) or "gemini"
    llm_provider: str = "groq"

    # Groq (OpenAI-compatible chat completions)
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_vision_model: str = "qwen/qwen3.8-27b"

    # Gemini (optional provider when LLM_PROVIDER=gemini)
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    gemini_vision_model: str = ""

    # Security
    jwt_secret: str = "change-me-to-a-long-random-secret-string-for-local-development"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 7 * 24 * 60

    # Storage
    data_dir: str = ""
    max_upload_mb: int = 25

    # Vector store
    chroma_collection: str = "multimodal_documents"

    # Embeddings
    embedding_model: str = "all-MiniLM-L6-v2"
    embedding_device: str = "cpu"
    embedding_backend: str = "auto"
    onnx_model_dir: str = ""

    # Retrieval
    top_k: int = 8
    min_relevance_score: float = 0.1
    # A chunk with no keyword match must reach this semantic score to be accepted alone.
    semantic_only_min_score: float = 0.35
    context_char_limit: int = 22000
    max_vision_images: int = 12

    # OCR / extraction
    tesseract_cmd: str = ""
    ocr_min_chars: int = 40
    enable_docling: bool = False

    # CORS
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Google OAuth (optional; when GOOGLE_CLIENT_ID is set, "Continue with Google" becomes active)
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:5173/auth/google/callback"
    google_scope: str = "openid email profile"

    @property
    def data_path(self) -> Path:
        return Path(self.data_dir).expanduser().resolve() if self.data_dir else ROOT_DIR / "data"

    @property
    def uploads_path(self) -> Path:
        return self.data_path / "uploads"

    @property
    def previews_path(self) -> Path:
        return self.data_path / "previews"

    @property
    def images_path(self) -> Path:
        return self.data_path / "images"

    @property
    def chroma_path(self) -> Path:
        return self.data_path / "chroma_db"

    @property
    def extracted_path(self) -> Path:
        return self.data_path / "extracted"

    @property
    def db_path(self) -> Path:
        return self.data_path / "app.db"

    @property
    def llm_provider_name(self) -> str:
        provider = (self.llm_provider or "groq").strip().lower()
        return provider if provider in ("groq", "gemini") else "groq"

    @property
    def provider_label(self) -> str:
        return "Groq" if self.llm_provider_name == "groq" else "Gemini"

    @property
    def api_key_env_name(self) -> str:
        return "GROQ_API_KEY" if self.llm_provider_name == "groq" else "GEMINI_API_KEY"

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key.strip())

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key.strip())

    @property
    def google_configured(self) -> bool:
        return bool(self.google_client_id.strip()) and bool(self.google_client_secret.strip())

    @property
    def llm_api_key(self) -> str:
        return self.groq_api_key if self.llm_provider_name == "groq" else self.gemini_api_key

    @property
    def llm_configured(self) -> bool:
        return self.groq_configured if self.llm_provider_name == "groq" else self.gemini_configured

    @property
    def llm_model(self) -> str:
        return self.groq_model if self.llm_provider_name == "groq" else self.gemini_model

    @property
    def vision_model(self) -> str:
        if self.llm_provider_name == "groq":
            return self.groq_vision_model.strip() or self.groq_model
        return self.gemini_vision_model.strip() or self.gemini_model

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def ensure_dirs(self) -> None:
        for path in (
            self.data_path,
            self.uploads_path,
            self.previews_path,
            self.images_path,
            self.chroma_path,
            self.extracted_path,
        ):
            path.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
