"""Hybrid multimodal retrieval: semantic search (ChromaDB) + BM25 keyword search + RRF fusion."""
from __future__ import annotations

import asyncio
import logging
import math
import re
from collections import Counter, defaultdict
from typing import Any

from ..config import get_settings
from ..database import db
from .embeddings import embedding_service
from .vector_store import vector_store

logger = logging.getLogger(__name__)

STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "am", "an", "and", "any", "are", "as", "at",
    "be", "because", "been", "before", "being", "below", "between", "both", "but", "by", "can", "could", "did",
    "do", "does", "doing", "down", "during", "each", "few", "for", "from", "further", "had", "has", "have",
    "having", "he", "her", "here", "hers", "herself", "him", "himself", "his", "how", "i", "if", "in", "into",
    "is", "it", "its", "itself", "just", "me", "more", "most", "my", "myself", "no", "nor", "not", "now", "of",
    "off", "on", "once", "only", "or", "other", "our", "ours", "ourselves", "out", "over", "own", "please",
    "same", "she", "should", "so", "some", "such", "than", "that", "the", "their", "theirs", "them", "themselves",
    "then", "there", "these", "they", "this", "those", "through", "to", "too", "under", "until", "up", "very",
    "was", "we", "were", "what", "when", "where", "which", "while", "who", "whom", "why", "will", "with",
    "would", "you", "your", "yours", "yourself", "yourselves", "tell", "give", "show", "explain", "document",
    "documents", "file", "files", "pdf", "uploaded", "report", "reports",
}

TOKEN_RE = re.compile(r"[a-z0-9]+(?:[.\-][a-z0-9]+)*")

MODE_TYPE_BOOSTS: dict[str, dict[str, float]] = {
    "analyze_table": {"table": 0.18, "docling": 0.03},
    "explain_image": {"image": 0.2, "diagram": 0.2, "chart": 0.16, "photo": 0.14},
    "interpret_chart": {"chart": 0.22, "diagram": 0.12, "image": 0.06},
}


def tokenize(text: str) -> list[str]:
    terms = []
    for token in TOKEN_RE.findall((text or "").lower()):
        if token in STOPWORDS:
            continue
        if len(token) < 2 and not token.isdigit():
            continue
        terms.append(token)
    return terms


def bm25_scores(query: str, docs: list[dict[str, Any]], k1: float = 1.5, b: float = 0.75) -> list[tuple[str, float]]:
    """Rank documents for a query with Okapi BM25. Returns (id, score) pairs, best first."""
    query_terms = tokenize(query)
    if not query_terms or not docs:
        return []

    corpus_terms = [tokenize(doc.get("content", "")) for doc in docs]
    n_docs = len(docs)
    avg_len = sum(len(terms) for terms in corpus_terms) / n_docs or 1.0
    doc_freq: Counter[str] = Counter()
    for terms in corpus_terms:
        doc_freq.update(set(terms))

    unique_query_terms = set(query_terms)
    idf = {
        term: math.log(1.0 + (n_docs - doc_freq[term] + 0.5) / (doc_freq[term] + 0.5))
        for term in unique_query_terms
        if doc_freq.get(term, 0) > 0
    }
    if not idf:
        return []

    results: list[tuple[str, float]] = []
    for doc, terms in zip(docs, corpus_terms):
        if not terms:
            continue
        counts = Counter(terms)
        length = len(terms)
        score = 0.0
        for term in unique_query_terms:
            freq = counts.get(term, 0)
            if freq == 0:
                continue
            denom = freq + k1 * (1.0 - b + b * length / avg_len)
            score += idf[term] * (freq * (k1 + 1.0)) / denom
        if score > 0:
            results.append((doc["id"], score))
    results.sort(key=lambda pair: (-pair[1], pair[0]))
    return results


def reciprocal_rank_fusion(
    rankings: dict[str, list[tuple[str, float]]],
    weights: dict[str, float] | None = None,
    k: int = 60,
) -> list[tuple[str, float]]:
    """Fuse ranked lists with weighted Reciprocal Rank Fusion."""
    weights = weights or {}
    fused: dict[str, float] = defaultdict(float)
    for name, ranked in rankings.items():
        weight = float(weights.get(name, 1.0))
        for rank, (doc_id, _score) in enumerate(ranked, start=1):
            fused[doc_id] += weight / (k + rank)
    return sorted(fused.items(), key=lambda pair: (-pair[1], pair[0]))


def passes_relevance_gate(
    semantic_score: float,
    keyword_score: float,
    *,
    min_score: float,
    semantic_only_min_score: float,
) -> bool:
    """Accept a chunk if it matches a keyword or has a strong enough meaning score alone."""
    if keyword_score > 0:
        return True
    return semantic_score >= max(min_score, semantic_only_min_score)


def balanced_merge(per_document: list[list[dict[str, Any]]], top_k: int) -> list[dict[str, Any]]:
    """Merge per-document rankings round-robin so each document gets a fair share."""
    if top_k <= 0 or not per_document:
        return []
    selected: list[dict[str, Any]] = []
    seen: set[str] = set()
    max_len = max((len(items) for items in per_document), default=0)
    for rank in range(max_len):
        for items in per_document:
            if rank >= len(items):
                continue
            chunk = items[rank]
            if chunk["id"] in seen:
                continue
            seen.add(chunk["id"])
            selected.append(chunk)
            if len(selected) >= top_k:
                return selected
    return selected


def ready_documents(user_id: str, document_ids: list[str] | None = None) -> dict[str, str]:
    """Return {document_id: filename} for ready documents owned by the user."""
    with db() as conn:
        if document_ids:
            placeholders = ",".join("?" for _ in document_ids)
            rows = conn.execute(
                f"SELECT id, filename FROM documents WHERE user_id = ? AND status = 'ready' AND id IN ({placeholders})",
                (user_id, *document_ids),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT id, filename FROM documents WHERE user_id = ? AND status = 'ready' ORDER BY created_at DESC LIMIT 100",
                (user_id,),
            ).fetchall()
    return {row["id"]: row["filename"] for row in rows}


class RetrievalService:
    async def retrieve(
        self,
        *,
        user_id: str,
        query: str,
        document_ids: list[str] | None = None,
        top_k: int | None = None,
        mode: str = "qa",
    ) -> dict[str, Any]:
        cfg = get_settings()
        top_k = top_k or cfg.top_k
        docs = ready_documents(user_id, document_ids)
        if not docs:
            return {"chunks": [], "stats": {"candidate_documents": 0, "semantic_candidates": 0, "keyword_candidates": 0, "selected": 0, "documents": []}}

        doc_ids = list(docs.keys())
        query_embedding = await asyncio.to_thread(embedding_service.embed_query, query)

        if mode == "compare" and len(doc_ids) > 1:
            ordered_docs = sorted(doc_ids)
            per_document = [
                self._retrieve_single(
                    user_id=user_id, query=query, query_embedding=query_embedding,
                    doc_map=docs, scope=[doc_id], top_k=top_k, mode=mode, cfg=cfg,
                )
                for doc_id in ordered_docs
            ]
            # Compare mode must include every selected document, even when top_k is smaller.
            chunks = balanced_merge(per_document, max(top_k, len(ordered_docs)))
        else:
            chunks = self._retrieve_single(
                user_id=user_id, query=query, query_embedding=query_embedding,
                doc_map=docs, scope=doc_ids, top_k=top_k, mode=mode, cfg=cfg,
            )

        if mode == "qa" and len(doc_ids) > 1 and len(chunks) < top_k:
            extra = self._retrieve_single(
                user_id=user_id, query=query, query_embedding=query_embedding,
                doc_map=docs, scope=doc_ids, top_k=top_k, mode=mode, cfg=cfg,
            )
            seen_ids = {chunk["id"] for chunk in chunks}
            for chunk in extra:
                if chunk["id"] in seen_ids:
                    continue
                chunks.append(chunk)
                seen_ids.add(chunk["id"])
                if len(chunks) >= top_k:
                    break

        return {
            "chunks": chunks,
            "stats": {
                "candidate_documents": len(doc_ids),
                "selected": len(chunks),
                "documents": sorted(doc_ids),
                "top_score": round(chunks[0]["score"], 4) if chunks else 0.0,
            },
        }

    def _retrieve_single(
        self,
        *,
        user_id: str,
        query: str,
        query_embedding: list[float],
        doc_map: dict[str, str],
        scope: list[str],
        top_k: int,
        mode: str,
        cfg,
    ) -> list[dict[str, Any]]:
        scope = [doc_id for doc_id in scope if doc_id in doc_map]
        if not scope:
            return []

        # 1. Semantic candidates from ChromaDB.
        semantic = vector_store.query(
            query_embedding=query_embedding,
            user_id=user_id,
            n_results=max(20, top_k * 3),
            document_ids=scope,
        )
        semantic = [item for item in semantic if item["metadata"].get("document_id") in doc_map]
        semantic_ranking = [(item["id"], item["semantic_score"]) for item in semantic]

        # 2. Keyword candidates from SQLite chunks using BM25.
        placeholders = ",".join("?" for _ in scope)
        with db() as conn:
            rows = conn.execute(
                f"SELECT id, document_id, page_number, chunk_type, content FROM chunks "
                f"WHERE user_id = ? AND document_id IN ({placeholders})",
                (user_id, *scope),
            ).fetchall()
        keyword_ranking = bm25_scores(query, [dict(row) for row in rows])[:30]
        keyword_top = keyword_ranking[: max(20, top_k * 3)]

        # 3. Build a unified candidate map.
        items: dict[str, dict[str, Any]] = {}
        for item in semantic:
            metadata = item["metadata"]
            doc_id = metadata.get("document_id", "")
            items[item["id"]] = {
                "id": item["id"],
                "document_id": doc_id,
                "filename": doc_map.get(doc_id, metadata.get("filename", "Document")),
                "page_number": int(metadata.get("page_number", 0) or 0),
                "chunk_type": metadata.get("chunk_type", "text"),
                "content": item["content"],
                "semantic_score": float(item["semantic_score"]),
                "keyword_score": 0.0,
            }
        rows_by_id = {row["id"]: dict(row) for row in rows}
        for chunk_id, score in keyword_ranking:
            if chunk_id in items:
                items[chunk_id]["keyword_score"] = float(score)
            elif chunk_id in rows_by_id:
                row = rows_by_id[chunk_id]
                items[chunk_id] = {
                    "id": chunk_id,
                    "document_id": row["document_id"],
                    "filename": doc_map.get(row["document_id"], "Document"),
                    "page_number": int(row["page_number"] or 0),
                    "chunk_type": row["chunk_type"],
                    "content": row["content"],
                    "semantic_score": 0.0,
                    "keyword_score": float(score),
                }

        # 4. Weighted Reciprocal Rank Fusion.
        fused = reciprocal_rank_fusion(
            {"semantic": semantic_ranking, "keyword": keyword_top},
            weights={"semantic": 1.0, "keyword": 0.85},
            k=60,
        )
        fused_map = dict(fused)
        max_fused = max(fused_map.values()) if fused_map else 1.0
        max_keyword = max((item["keyword_score"] for item in items.values()), default=0.0)

        min_score = cfg.min_relevance_score
        boosts = MODE_TYPE_BOOSTS.get(mode, {})
        candidates: list[dict[str, Any]] = []
        for chunk_id, item in items.items():
            semantic_score = item["semantic_score"]
            keyword_norm = item["keyword_score"] / max_keyword if max_keyword > 0 else 0.0
            relevance = 0.62 * semantic_score + 0.38 * keyword_norm
            accepted = passes_relevance_gate(
                semantic_score,
                item["keyword_score"],
                min_score=min_score,
                semantic_only_min_score=cfg.semantic_only_min_score,
            )
            if not accepted:
                continue
            rrf_norm = fused_map.get(chunk_id, 0.0) / max_fused if max_fused > 0 else 0.0
            bonus = boosts.get(item["chunk_type"], 0.0)
            item["score"] = round(min(1.0, 0.65 * (relevance + bonus) + 0.35 * rrf_norm), 6)
            item["rrf_score"] = round(fused_map.get(chunk_id, 0.0), 6)
            candidates.append(item)

        candidates.sort(key=lambda entry: (-entry["score"], -entry["semantic_score"], entry["id"]))

        # 5. Context selection. For table/chart/image modes, reserve part of the budget for the matching
        #    modality first. Then fill the rest by score, limiting near-duplicate page coverage.
        preferred_types = {kind for kind, bonus in boosts.items() if bonus >= 0.1}
        preferred_quota = max(2, top_k // 2) if preferred_types else 0
        preferred = [chunk for chunk in candidates if chunk["chunk_type"] in preferred_types][:preferred_quota]
        selected: list[dict[str, Any]] = []
        chosen: set[str] = set()

        def try_add(chunk: dict[str, Any], enforce_page_limit: bool = True) -> None:
            if len(selected) >= top_k or chunk["id"] in chosen:
                return
            key = (chunk["document_id"], chunk["page_number"])
            if enforce_page_limit and page_counts[key] >= 2 and len(candidates) + len(preferred) > top_k:
                return
            selected.append(chunk)
            chosen.add(chunk["id"])
            page_counts[key] += 1

        page_counts: Counter[tuple[str, int]] = Counter()
        for chunk in preferred:
            try_add(chunk, enforce_page_limit=False)
        for chunk in candidates:
            try_add(chunk)
        if len(selected) < top_k:
            for chunk in candidates:
                try_add(chunk, enforce_page_limit=False)
        order = {chunk["id"]: index for index, chunk in enumerate(candidates)}
        selected.sort(key=lambda chunk: order.get(chunk["id"], 10**9))
        return selected


retrieval_service = RetrievalService()
