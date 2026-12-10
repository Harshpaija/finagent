from app.rag.chunking import chunk_pages, is_heading, is_table_line
from app.rag.loaders import _paginate

PAGES = [
    {
        "page": 1,
        "text": "COMPANY HIGHLIGHTS\nAcme grew steadily. Revenue rose because of demand. Margins were stable across segments.\n\n"
        "CONSOLIDATED STATEMENTS OF INCOME\nFiscal Year | Revenue | Net Income\nFY2024 | 11,409 | 1,197\nFY2025 | 12,778 | 1,886",
    },
    {"page": 2, "text": "MANAGEMENT'S DISCUSSION AND ANALYSIS\n" + "Revenue increased due to demand. " * 80},
]


def test_chunks_keep_page_and_section_metadata():
    chunks = chunk_pages(PAGES, "doc1", "acme.pdf")
    assert chunks and all(c["document_id"] == "doc1" for c in chunks)
    assert {c["page_number"] for c in chunks} == {1, 2}
    assert all(c["section"] for c in chunks)
    assert [c["chunk_index"] for c in chunks] == list(range(len(chunks)))


def test_table_stays_in_one_chunk():
    chunks = chunk_pages(PAGES, "d", "a.pdf")
    tables = [c for c in chunks if c["metadata"]["kind"] == "table"]
    assert len(tables) == 1
    assert "FY2024 | 11,409" in tables[0]["content"] and "FY2025 | 12,778" in tables[0]["content"]
    assert tables[0]["section"] == "CONSOLIDATED STATEMENTS OF INCOME"


def test_long_text_is_split_with_bounded_size():
    chunks = [c for c in chunk_pages(PAGES, "d", "a.pdf") if c["page_number"] == 2]
    assert len(chunks) > 1
    assert all(len(c["content"]) <= 1500 for c in chunks)


def test_heading_and_table_detection():
    assert is_heading("CONSOLIDATED BALANCE SHEETS")
    assert is_heading("Item 7. Management's Discussion")
    assert not is_heading("Revenue increased by 10 percent in 2024, driven by demand.")
    assert is_table_line("FY2025 | 12,778 | 1,886")
    assert not is_table_line("Revenue increased due to demand.")


def test_page_markers_are_respected():
    pages = _paginate("--- Page 1 ---\nfirst\n--- Page 2 ---\nsecond")
    assert [(p["page"], p["text"]) for p in pages] == [(1, "first"), (2, "second")]
