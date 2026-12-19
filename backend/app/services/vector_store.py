"""ChromaDB persistent vector store wrapper."""
from __future__ import annotations

import logging
import threading
from typing import Any

from ..config import settings

logger = logging.getLogger(__name__)


class VectorStoreError(Exception):
    """Raised for vector store failures."""


class VectorStore:
    def __init__(self) -> None:
        self._client = None
        self._collection = None
        self._lock = threading.Lock()
        self._count_cache: int | None = None

    def _ensure(self):
        if self._collection is not None:
            return self._collection
        with self._lock:
            if self._collection is not None:
                return self._collection
            try:
                import chromadb
                from chromadb.config import Settings as ChromaSettings

                settings.ensure_dirs()
                self._client = chromadb.PersistentClient(
                    path=str(settings.chroma_path),
                    settings=ChromaSettings(anonymized_telemetry=False),
                )
                self._collection = self._client.get_or_create_collection(
                    name=settings.chroma_collection,
                    metadata={"hnsw:space": "cosine"},
                )
            except Exception as exc:
                logger.exception("Could not open ChromaDB")
                raise VectorStoreError("The vector database could not be opened.") from exc
        return self._collection

    @staticmethod
    def _where(user_id: str, document_ids: list[str] | None = None) -> dict[str, Any]:
        if document_ids:
            return {"$and": [{"user_id": user_id}, {"document_id": {"$in": list(document_ids)}}]}
        return {"user_id": user_id}

    def upsert(
        self,
        *,
        ids: list[str],
        embeddings: list[list[float]],
        documents: list[str],
        metadatas: list[dict[str, Any]],
    ) -> None:
        if not ids:
            return
        collection = self._ensure()
        try:
            collection.upsert(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)
            self._count_cache = None
        except Exception as exc:
            logger.exception("Chroma upsert failed")
            raise VectorStoreError("Could not store document embeddings in the vector database.") from exc

    def query(
        self,
        *,
        query_embedding: list[float],
        user_id: str,
        n_results: int,
        document_ids: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        collection = self._ensure()
        try:
            total = self.count()
            if total == 0:
                return []
            result = collection.query(
                query_embeddings=[query_embedding],
                n_results=min(max(1, n_results), total),
                where=self._where(user_id, document_ids),
                include=["documents", "metadatas", "distances"],
            )
        except Exception as exc:
            logger.exception("Chroma query failed")
            raise VectorStoreError("Vector search failed.") from exc

        ids = (result.get("ids") or [[]])[0]
        documents = (result.get("documents") or [[]])[0]
        metadatas = (result.get("metadatas") or [[]])[0]
        distances = (result.get("distances") or [[]])[0]

        items: list[dict[str, Any]] = []
        for index, chunk_id in enumerate(ids):
            metadata = metadatas[index] if index < len(metadatas) else {}
            distance = float(distances[index]) if index < len(distances) else 1.0
            items.append(
                {
                    "id": chunk_id,
                    "content": documents[index] if index < len(documents) else "",
                    "metadata": metadata or {},
                    "semantic_score": max(0.0, min(1.0, 1.0 - distance)),
                }
            )
        return items

    def delete_document(self, user_id: str, document_id: str) -> None:
        try:
            collection = self._ensure()
            collection.delete(where={"$and": [{"user_id": user_id}, {"document_id": document_id}]})
            self._count_cache = None
        except Exception as exc:
            logger.warning("Could not delete vectors for document %s: %s", document_id, exc)

    def delete_ids(self, ids: list[str]) -> None:
        if not ids:
            return
        try:
            collection = self._ensure()
            for start in range(0, len(ids), 500):
                collection.delete(ids=ids[start : start + 500])
            self._count_cache = None
        except Exception as exc:
            logger.warning("Could not delete %d vectors: %s", len(ids), exc)

    def count(self) -> int:
        if self._count_cache is not None:
            return self._count_cache
        try:
            value = int(self._ensure().count())
            self._count_cache = value
            return value
        except Exception:
            return 0


vector_store = VectorStore()
