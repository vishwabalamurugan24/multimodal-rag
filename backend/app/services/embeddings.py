"""Local embedding service with Sentence Transformers primary and ONNX fallback."""
from __future__ import annotations

import logging
import threading
from pathlib import Path

import numpy as np

from ..config import settings

logger = logging.getLogger(__name__)

DEFAULT_ONNX_DIR = Path.home() / ".cache" / "chroma" / "onnx_models" / "all-MiniLM-L6-v2" / "onnx"


class EmbeddingError(Exception):
    pass


def _resolve_onnx_dir() -> Path:
    if settings.onnx_model_dir.strip():
        return Path(settings.onnx_model_dir).expanduser()
    return DEFAULT_ONNX_DIR


def _onnx_files_present(directory: Path) -> bool:
    return (directory / "model.onnx").exists() and (directory / "tokenizer.json").exists()


def _ensure_onnx_files(directory: Path) -> Path:
    """Download the small MiniLM ONNX model when it is missing.

    The ONNX backend uses much less memory than PyTorch, so it is the safe default
    for small hosts such as Render's free tier.
    """
    if _onnx_files_present(directory):
        return directory
    try:
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2

        ONNXMiniLM_L6_V2()._download_model_if_not_exists()
        chroma_dir = ONNXMiniLM_L6_V2.DOWNLOAD_PATH / ONNXMiniLM_L6_V2.EXTRACTED_FOLDER_NAME
        if _onnx_files_present(chroma_dir):
            logger.info("Downloaded ONNX embedding model to %s", chroma_dir)
            return chroma_dir
    except Exception as exc:
        logger.info("Could not download the ONNX embedding model: %s", exc)
    return directory


class _OnnxBackend:
    def __init__(self, model_dir: Path) -> None:
        self.model_dir = model_dir
        import onnxruntime as ort
        from tokenizers import Tokenizer

        tokenizer_path = model_dir / "tokenizer.json"
        model_path = model_dir / "model.onnx"
        if not tokenizer_path.exists() or not model_path.exists():
            raise FileNotFoundError("ONNX model files missing in %s" % model_dir)
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0, pad_token="[PAD]")
        opts = ort.SessionOptions()
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.session = ort.InferenceSession(
            str(model_path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        self._input_names = {i.name for i in self.session.get_inputs()}

    def encode(self, texts, batch_size=32, normalize=True):
        if not texts:
            return []
        out = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            encoded = self.tokenizer.encode_batch(batch)
            input_ids = np.array([e.ids for e in encoded], dtype=np.int64)
            attention_mask = np.array([e.attention_mask for e in encoded], dtype=np.int64)
            token_type_ids = np.zeros_like(input_ids, dtype=np.int64)
            feeds = {"input_ids": input_ids, "attention_mask": attention_mask}
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = token_type_ids
            outputs = self.session.run(None, feeds)
            last_hidden = np.asarray(outputs[0], dtype=np.float32)
            mask = attention_mask[:, :, None].astype(np.float32)
            summed = (last_hidden * mask).sum(axis=1)
            counts = np.clip(mask.sum(axis=1), 1e-9, None)
            pooled = summed / counts
            if normalize:
                norms = np.linalg.norm(pooled, axis=1, keepdims=True)
                pooled = pooled / np.clip(norms, 1e-12, None)
            out.extend(pooled.tolist())
        return out


class EmbeddingService:
    def __init__(self) -> None:
        self._backend_type = None
        self._backend = None
        self._lock = threading.Lock()
        self._load_error = None

    @property
    def loaded(self) -> bool:
        return self._backend is not None

    @property
    def backend_label(self) -> str:
        return self._backend_type or "not_loaded"

    @property
    def model_name(self) -> str:
        return settings.embedding_model

    def _try_st_local(self):
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(settings.embedding_model, device=settings.embedding_device, local_files_only=True)

    def _load(self):
        backend_setting = (settings.embedding_backend or "auto").strip().lower()

        # ONNX first: it needs far less memory than PyTorch (sentence-transformers).
        if backend_setting in ("auto", "onnx"):
            onnx_dir = _resolve_onnx_dir()
            if not _onnx_files_present(onnx_dir):
                onnx_dir = _ensure_onnx_files(onnx_dir)
            if _onnx_files_present(onnx_dir):
                try:
                    backend = _OnnxBackend(onnx_dir)
                    self._backend_type = "onnx_fallback"
                    self._backend = backend
                    self._load_error = None
                    logger.info("Embedding backend: ONNX (%s)", onnx_dir)
                    return
                except Exception as exc:
                    if backend_setting == "onnx":
                        raise
                    logger.warning("ONNX backend failed to load: %s", exc)
            elif backend_setting == "onnx":
                raise FileNotFoundError("ONNX model files are missing in %s" % onnx_dir)
            else:
                logger.info("ONNX model files are not available in %s", onnx_dir)

        if backend_setting == "sentence_transformers":
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(settings.embedding_model, device=settings.embedding_device)
            self._backend_type = "sentence_transformers"
            self._backend = model
            self._load_error = None
            logger.info("Embedding backend: Sentence Transformers")
            return

        try:
            model = self._try_st_local()
            self._backend_type = "sentence_transformers"
            self._backend = model
            self._load_error = None
            logger.info("Embedding backend: Sentence Transformers (cached local model)")
            return
        except Exception as exc:
            logger.info("No locally cached Sentence Transformers model: %s", exc)

        from sentence_transformers import SentenceTransformer

        model = SentenceTransformer(settings.embedding_model, device=settings.embedding_device)
        self._backend_type = "sentence_transformers"
        self._backend = model
        self._load_error = None
        logger.info("Embedding backend: Sentence Transformers (download)")

    def _ensure_model(self):
        if self._backend is not None:
            return self._backend
        with self._lock:
            if self._backend is not None:
                return self._backend
            try:
                self._load()
            except Exception as exc:
                self._load_error = str(exc)
                logger.exception("Embedding model failed to load")
                raise EmbeddingError(
                    "Could not load the local embedding model "
                    "'%s'. Check your internet connection for the first download, "
                    "or set EMBEDDING_MODEL to a model already cached on this computer." % settings.embedding_model
                ) from exc
        return self._backend

    def embed_documents(self, texts):
        if not texts:
            return []
        backend = self._ensure_model()
        try:
            if self._backend_type == "onnx_fallback":
                return backend.encode(texts, batch_size=32, normalize=True)
            vectors = backend.encode(
                texts,
                batch_size=32,
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            return vectors.tolist()
        except Exception as exc:
            logger.exception("Embedding documents failed")
            raise EmbeddingError("Could not generate embeddings for this document.") from exc

    def embed_query(self, text):
        backend = self._ensure_model()
        try:
            if self._backend_type == "onnx_fallback":
                return backend.encode([text], batch_size=1, normalize=True)[0]
            vector = backend.encode(
                [text],
                normalize_embeddings=True,
                show_progress_bar=False,
                convert_to_numpy=True,
            )
            return vector[0].tolist()
        except Exception as exc:
            logger.exception("Embedding query failed")
            raise EmbeddingError("Could not generate an embedding for the question.") from exc


embedding_service = EmbeddingService()
