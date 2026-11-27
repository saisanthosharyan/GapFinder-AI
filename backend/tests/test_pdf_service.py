import pymupdf
import pytest

from app.services.pdf_service import (
    PDFExtractionError,
    extract_pdf_pages,
)


def create_pdf(path, page_texts):
    document = pymupdf.open()

    for text in page_texts:
        page = document.new_page()

        if text:
            page.insert_text((72, 72), text)

    document.save(path)
    document.close()


def test_extract_text_with_original_page_numbers(tmp_path):
    pdf_path = tmp_path / "study-notes.pdf"

    create_pdf(
        pdf_path,
        [
            "Biology is the study of life.",
            "Photosynthesis converts light energy into chemical energy.",
        ],
    )

    pages = extract_pdf_pages(pdf_path)

    assert len(pages) == 2
    assert pages[0]["page_number"] == 1
    assert "Biology" in pages[0]["text"]
    assert pages[1]["page_number"] == 2
    assert "Photosynthesis" in pages[1]["text"]


def test_empty_pdf_text_is_rejected(tmp_path):
    pdf_path = tmp_path / "empty.pdf"
    create_pdf(pdf_path, ["", ""])

    with pytest.raises(
        PDFExtractionError,
        match="No extractable text",
    ):
        extract_pdf_pages(pdf_path)


def test_corrupted_pdf_is_rejected(tmp_path):
    pdf_path = tmp_path / "corrupted.pdf"
    pdf_path.write_bytes(b"This is not a valid PDF.")

    with pytest.raises(PDFExtractionError):
        extract_pdf_pages(pdf_path)
