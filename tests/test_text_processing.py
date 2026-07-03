from app.text_processing import chunk_text, detect_section_ref, split_pages


def test_detects_vietnamese_article_reference() -> None:
    assert detect_section_ref("Điều 5. Quy định chung\nNội dung") == "Điều 5. Quy định chung"


def test_split_pages_uses_form_feed_page_numbers() -> None:
    pages = split_pages("page one\fpage two")
    assert [page.number for page in pages] == [1, 2]
    assert pages[1].text == "page two"


def test_chunk_text_preserves_page_and_overlap() -> None:
    text = "A" * 80 + "\n\n" + "B" * 80
    chunks = chunk_text(text, max_chars=100, overlap_chars=10)
    assert len(chunks) == 2
    assert chunks[0].page_number is None
    assert chunks[1].text.startswith("A" * 10)

