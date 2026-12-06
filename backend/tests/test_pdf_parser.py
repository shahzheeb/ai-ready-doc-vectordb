import pymupdf

from app.services.pdf_parser import parse_pdf_bytes


def _make_sample_pdf(pages: list[str]) -> bytes:
    doc = pymupdf.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(pymupdf.Rect(50, 50, 540, 750), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def test_parse_pdf_preserves_pages_and_chunks() -> None:
    page1_text = " ".join(["Alpha beta gamma delta."] * 35)
    page2_text = "Second page concise summary with key facts."
    pdf_bytes = _make_sample_pdf([page1_text, page2_text])

    parsed = parse_pdf_bytes(pdf_bytes, chunk_size=220, chunk_overlap=40)

    assert parsed.page_count == 2
    assert len(parsed.chunks) >= 3
    assert parsed.chunks[0].page_number == 1
    assert parsed.chunks[-1].page_number == 2
    assert [c.chunk_index for c in parsed.chunks] == list(range(len(parsed.chunks)))
    assert all("\x00" not in c.content for c in parsed.chunks)


def test_parse_pdf_empty_pages_returns_no_chunks() -> None:
    pdf_bytes = _make_sample_pdf(["", "   "])
    parsed = parse_pdf_bytes(pdf_bytes)

    assert parsed.page_count == 2
    assert parsed.chunks == []
