"""Health and capability status routes."""
from __future__ import annotations

import importlib.util

from fastapi import APIRouter

from ..config import get_settings
from ..models import SystemStatus
from ..services.embeddings import embedding_service
from ..services.extraction import ALLOWED_EXTENSIONS
from ..services.ocr import resolve_tesseract_cmd, tesseract_available
from ..services.vector_store import vector_store

router = APIRouter(tags=["System"])


@router.get("/health")
def health() -> dict:
    return {"status": "ok", "app": get_settings().app_name}


@router.get("/system/status", response_model=SystemStatus)
def system_status() -> SystemStatus:
    cfg = get_settings()
    return SystemStatus(
        app_name=cfg.app_name,
        llm_provider=cfg.provider_label,
        llm_configured=cfg.llm_configured,
        llm_model=cfg.llm_model,
        llm_vision_model=cfg.vision_model,
        llm_key_env=cfg.api_key_env_name,
        gemini_configured=cfg.gemini_configured,
        gemini_model=cfg.gemini_model,
        gemini_vision_model=cfg.gemini_vision_model.strip() or cfg.gemini_model,
        embedding_model=cfg.embedding_model,
        embedding_backend=embedding_service.backend_label,
        embedding_loaded=embedding_service.loaded,
        tesseract_available=tesseract_available(),
        tesseract_configured=bool(resolve_tesseract_cmd()),
        docling_available=importlib.util.find_spec("docling") is not None,
        docling_enabled=cfg.enable_docling,
        vector_count=vector_store.count(),
        max_upload_mb=cfg.max_upload_mb,
        supported_extensions=ALLOWED_EXTENSIONS,
        data_dir=str(cfg.data_path),
        persistent_storage=cfg.data_is_persistent,
    )
