"""Unit tests for evidence formatting and citation verification."""
from app.services.llm import build_citations, build_evidence_block, sanitize_citations


def sample_chunks():
    return [
        {
            "document_id": "doc-1",
            "filename": "report.pdf",
            "page_number": 3,
            "chunk_type": "table",
            "content": "| Year | Revenue |\n| --- | --- |\n| 2024 | 42 |",
            "score": 0.87,
        },
        {
            "document_id": "doc-2",
            "filename": "chart-notes.pdf",
            "page_number": 0,
            "chunk_type": "chart",
            "content": "CHART: Revenue trend. Revenue rises every quarter.",
            "score": 0.72,
        },
    ]


def test_evidence_block_has_sequential_labels_and_location():
    block = build_evidence_block(sample_chunks())
    assert "[Evidence S1]" in block
    assert "[/Evidence S1]" in block
    assert "Document: report.pdf" in block
    assert "Location: page 3" in block
    assert "Type: table" in block
    assert "Location: document-wide" in block
    assert "[Evidence S2]" in block


def test_sanitize_citations_keeps_valid_and_removes_invalid():
    answer = "Revenue reached 42 [S1]. Costs fell [S7]. Trend is upward [S2]. Again [S1]."
    cleaned, cited = sanitize_citations(answer, {"S1", "S2"})
    assert "[S7]" not in cleaned
    assert "[S1]" in cleaned and "[S2]" in cleaned
    assert cited == ["S1", "S2"]


def test_sanitize_citations_cleans_spacing_after_removal():
    cleaned, cited = sanitize_citations("Revenue reached 42 [S9].", {"S1"})
    assert cleaned == "Revenue reached 42."
    assert cited == []


def test_sanitize_citations_parses_grouped_labels():
    cleaned, cited = sanitize_citations(
        "Revenue rose [S1, S2] and costs fell [S1;S2].", {"S1", "S2"}
    )
    assert cleaned == "Revenue rose [S1, S2] and costs fell [S1, S2]."
    assert cited == ["S1", "S2"]


def test_sanitize_citations_drops_invalid_labels_inside_a_group():
    cleaned, cited = sanitize_citations("Revenue rose [S2, S9] and fell [S7, S8].", {"S1", "S2"})
    assert "[S9]" not in cleaned
    assert "[S7" not in cleaned and "[S8" not in cleaned
    assert "[S2]" in cleaned
    assert "and fell" in cleaned
    assert cited == ["S2"]


def test_sanitize_citations_deduplicates_labels_in_a_group():
    cleaned, cited = sanitize_citations("Revenue rose [S1, S1, S2].", {"S1", "S2"})
    assert cleaned == "Revenue rose [S1, S2]."
    assert cited == ["S1", "S2"]


def test_sanitize_citations_accepts_full_width_brackets():
    cleaned, cited = sanitize_citations("Revenue reached 42 【S1】.", {"S1"})
    assert cleaned == "Revenue reached 42 [S1]."
    assert cited == ["S1"]


def test_build_citations_only_includes_requested_labels():
    citations = build_citations(sample_chunks(), ["S2", "S1", "S9"])
    assert [citation["id"] for citation in citations] == ["S2", "S1"]
    first = citations[1]
    assert first["document_id"] == "doc-1"
    assert first["filename"] == "report.pdf"
    assert first["page_number"] == 3
    assert first["chunk_type"] == "table"
    assert first["score"] == 0.87
    assert "Revenue" in first["snippet"]


def test_build_citations_truncates_long_snippets():
    chunk = dict(sample_chunks()[0], content="word " * 200)
    citation = build_citations([chunk], ["S1"])[0]
    assert len(citation["snippet"]) <= 421
    assert citation["snippet"].endswith("…")
