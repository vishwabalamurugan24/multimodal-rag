"""Unit tests for text chunking, table formatting and multimodal chunk construction."""
from app.services.chunking import (
    build_docling_chunks,
    build_page_chunks,
    clean_text,
    rows_to_markdown,
    split_text,
)


def test_clean_text_normalises_whitespace():
    raw = "  Hello   world \r\n\r\n\r\nSecond\tline\x00  "
    assert clean_text(raw) == "Hello world\n\nSecond line"


def test_split_text_returns_empty_for_blank():
    assert split_text("   \n\n ") == []


def test_split_text_keeps_short_text_whole():
    assert split_text("A short paragraph.", chunk_size=100) == ["A short paragraph."]


def test_split_text_splits_long_text_and_keeps_overlap():
    sentences = [f"Sentence number {i} contains enough words to fill the chunk." for i in range(40)]
    text = " ".join(sentences)
    chunks = split_text(text, chunk_size=320, overlap=60)
    assert len(chunks) > 3
    for chunk in chunks:
        assert len(chunk) <= 320 + 60 + 5
    # Consecutive chunks share at least one sentence from the overlap window.
    for previous, following in zip(chunks, chunks[1:]):
        previous_units = set(previous.split("Sentence number ")[1:])
        following_units = set(following.split("Sentence number ")[1:])
        assert previous_units & following_units or any(
            unit.split(".")[0].strip() in following for unit in previous.split(".") if unit.strip()
        )


def test_split_text_hard_splits_unbroken_content():
    chunks = split_text("x" * 2500, chunk_size=500, overlap=50)
    assert len(chunks) >= 5
    assert all(len(chunk) <= 550 for chunk in chunks)


def test_rows_to_markdown_builds_table_and_escapes_pipes():
    rows = [["Metric", "Value | Unit"], ["Revenue", "42"], ["", ""], [None, None]]
    markdown = rows_to_markdown(rows)
    assert "| Metric | Value \\| Unit |" in markdown
    assert "| --- | --- |" in markdown
    assert "| Revenue | 42 |" in markdown
    assert markdown.count("\n") == 2


def test_rows_to_markdown_rejects_non_tables():
    assert rows_to_markdown([["Only one row", "here"]]) == ""
    assert rows_to_markdown([]) == ""


def test_build_page_chunks_combines_all_modalities():
    pages = [
        {
            "page_number": 2,
            "text": "Revenue grew by 12 percent in the second quarter.",
            "ocr_text": "Scanned footer text",
            "tables": [{"markdown": "| Year | Revenue |\n| --- | --- |\n| 2024 | 42 |"}],
            "images": [
                {
                    "vision": {
                        "status": "ok",
                        "kind": "chart",
                        "title": "Quarterly revenue",
                        "description": "Bar chart showing revenue rising from Q1 to Q4.",
                        "insights": ["Q4 is the highest quarter"],
                        "extracted_text": "Revenue ($M)",
                    }
                },
                {
                    "vision": {
                        "status": "unavailable",
                        "kind": "other",
                        "title": "",
                        "description": "",
                        "insights": [],
                        "extracted_text": "",
                    }
                },
            ],
        }
    ]
    chunks = build_page_chunks(pages, "annual-report.pdf")
    types = [chunk["chunk_type"] for chunk in chunks]
    assert types == ["text", "ocr", "table", "chart"]
    assert [chunk["chunk_index"] for chunk in chunks] == [0, 1, 2, 3]
    chart_chunk = chunks[-1]
    assert "Quarterly revenue" in chart_chunk["content"]
    assert "Q4 is the highest quarter" in chart_chunk["content"]
    assert chart_chunk["metadata"]["filename"] == "annual-report.pdf"
    assert chart_chunk["page_number"] == 2


def test_build_docling_chunks_are_document_wide():
    chunks = build_docling_chunks("# Report\n\n" + "Content. " * 200, "report.pdf")
    assert chunks
    assert all(chunk["chunk_type"] == "docling" for chunk in chunks)
    assert all(chunk["page_number"] == 0 for chunk in chunks)
    assert chunks[0]["metadata"]["engine"] == "docling"
