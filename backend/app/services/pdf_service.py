from pathlib import Path

import pymupdf


class PDFExtractionError(ValueError):
    """Raised when a PDF cannot be safely or meaningfully extracted."""


def extract_pdf_pages(pdf_path: str | Path) -> list[dict]:
    extracted_pages = []

    try:
        with pymupdf.open(pdf_path) as document:
            if document.is_encrypted:
                raise PDFExtractionError(
                    "Password-protected PDFs are not supported."
                )

            if document.page_count == 0:
                raise PDFExtractionError("The PDF contains no pages.")

            for page_number, page in enumerate(document, start=1):
                text = page.get_text("text").strip()

                if text:
                    extracted_pages.append(
                        {
                            "page_number": page_number,
                            "text": text,
                        }
                    )

    except PDFExtractionError:
        raise
    except Exception as exc:
        raise PDFExtractionError(
            "The uploaded file could not be read as a valid PDF."
        ) from exc

    if not extracted_pages:
        raise PDFExtractionError(
            "No extractable text was found. The PDF may contain scanned images."
        )

    return extracted_pages
