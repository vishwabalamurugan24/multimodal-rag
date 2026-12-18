"""Unit tests for BM25 keyword search, RRF fusion and tokenisation."""
import asyncio

from app.services import retrieval as retrieval_module
from app.services.retrieval import (
    RetrievalService,
    balanced_merge,
    bm25_scores,
    passes_relevance_gate,
    reciprocal_rank_fusion,
    tokenize,
)


def test_tokenize_removes_stopwords_and_keeps_numbers():
    tokens = tokenize("What is the total revenue for 2024 in the report?")
    assert "what" not in tokens
    assert "the" not in tokens
    assert "report" not in tokens  # domain stopword added to avoid matching every document
    assert "total" in tokens and "revenue" in tokens and "2024" in tokens


def test_bm25_ranks_matching_document_first():
    docs = [
        {"id": "a", "content": "Employee leave policy and holiday calendar."},
        {"id": "b", "content": "Quarterly revenue reached 42 million dollars in 2024."},
        {"id": "c", "content": "Office cafeteria menu for next week."},
    ]
    ranked = bm25_scores("What was the revenue in 2024?", docs)
    assert ranked
    assert ranked[0][0] == "b"
    assert all(score > 0 for _, score in ranked)


def test_bm25_returns_empty_without_matching_terms():
    docs = [{"id": "a", "content": "Cafeteria menu"}]
    assert bm25_scores("quantum chromodynamics", docs) == []
    assert bm25_scores("the and of", docs) == []
    assert bm25_scores("menu", []) == []


def test_bm25_rewards_rarer_terms():
    docs = [
        {"id": "common", "content": "annual report summary annual report summary"},
        {"id": "rare", "content": "annual summary with solvency ratio"},
    ]
    ranked = bm25_scores("solvency", docs)
    assert [doc_id for doc_id, _ in ranked] == ["rare"]


def test_rrf_fuses_rankings_and_rewards_agreement():
    fused = reciprocal_rank_fusion(
        {
            "semantic": [("a", 0.9), ("b", 0.8), ("c", 0.7)],
            "keyword": [("c", 5.0), ("a", 3.0)],
        },
        weights={"semantic": 1.0, "keyword": 0.85},
        k=60,
    )
    scores = dict(fused)
    # "a" appears high in both lists, so it must beat "b" (semantic only).
    assert scores["a"] > scores["b"]
    assert scores["c"] > scores["b"]
    assert fused[0][0] in {"a", "c"}
    assert all(score > 0 for _, score in fused)


def test_rrf_handles_empty_input():
    assert reciprocal_rank_fusion({}) == []
    assert reciprocal_rank_fusion({"semantic": [], "keyword": []}) == []


def test_relevance_gate_rejects_weak_semantic_only_matches():
    # Mean similarity probe: unrelated question/passage pairs scored 0.145 and 0.223.
    for score in (0.145, 0.223, 0.349):
        assert not passes_relevance_gate(
            score, 0.0, min_score=0.1, semantic_only_min_score=0.35
        )
    assert passes_relevance_gate(0.35, 0.0, min_score=0.1, semantic_only_min_score=0.35)
    assert passes_relevance_gate(0.5, 0.0, min_score=0.1, semantic_only_min_score=0.35)


def test_relevance_gate_accepts_keyword_matches_and_respects_higher_min_score():
    # A keyword match passes even with a low meaning score.
    assert passes_relevance_gate(0.05, 1.2, min_score=0.1, semantic_only_min_score=0.35)
    # min_score can be raised above the semantic-only floor.
    assert not passes_relevance_gate(0.3, 0.0, min_score=0.4, semantic_only_min_score=0.35)
    assert passes_relevance_gate(0.4, 0.0, min_score=0.4, semantic_only_min_score=0.35)


def _chunks(doc, count):
    return [{"id": f"{doc}-{rank}", "document_id": doc, "score": 1.0 - rank / 100} for rank in range(count)]


def test_balanced_merge_gives_weak_document_a_fair_share():
    strong = _chunks("strong", 5)
    weak = _chunks("weak", 1)
    merged = balanced_merge([strong, weak], top_k=4)
    assert [chunk["id"] for chunk in merged] == ["strong-0", "weak-0", "strong-1", "strong-2"]
    assert sum(1 for chunk in merged if chunk["document_id"] == "weak") == 1


def test_balanced_merge_respects_top_k_and_deduplicates():
    first = [{"id": "a", "document_id": "doc-a"}, {"id": "shared", "document_id": "doc-a"}]
    second = [{"id": "shared", "document_id": "doc-b"}, {"id": "b", "document_id": "doc-b"}]
    merged = balanced_merge([first, second], top_k=3)
    assert len(merged) == 3
    assert [chunk["id"] for chunk in merged] == ["a", "shared", "b"]
    assert balanced_merge([first, second], top_k=0) == []
    assert balanced_merge([], top_k=5) == []


def test_compare_mode_gives_every_document_a_slot_when_top_k_is_smaller(monkeypatch):
    docs = {"doc-b": "b.pdf", "doc-a": "a.pdf", "doc-c": "c.pdf"}
    monkeypatch.setattr(retrieval_module, "ready_documents", lambda user_id, document_ids=None: docs)
    monkeypatch.setattr(retrieval_module.embedding_service, "embed_query", lambda text: [0.0])

    service = RetrievalService()

    def fake_retrieve_single(**kwargs):
        doc_id = kwargs["scope"][0]
        return [{"id": f"{doc_id}-0", "document_id": doc_id, "score": 1.0}]

    monkeypatch.setattr(service, "_retrieve_single", fake_retrieve_single)
    result = asyncio.run(
        service.retrieve(
            user_id="user-1",
            query="compare the documents",
            document_ids=list(docs.keys()),
            top_k=2,
            mode="compare",
        )
    )
    chunks = result["chunks"]
    assert [chunk["document_id"] for chunk in chunks] == ["doc-a", "doc-b", "doc-c"]
    assert len(chunks) == 3  # top_k was 2, but every selected document must appear


def test_balanced_merge_handles_more_than_eight_documents_deterministically():
    per_document = [_chunks(f"doc-{index:02d}", 2) for index in range(10)]
    first = balanced_merge(per_document, top_k=8)
    second = balanced_merge(per_document, top_k=8)
    assert [chunk["id"] for chunk in first] == [chunk["id"] for chunk in second]
    # Round-robin gives every one of the 10 documents its first result before any second result.
    assert len(first) == 8
    assert all(chunk["id"].endswith("-0") for chunk in first)
    assert len({chunk["document_id"] for chunk in first}) == 8
