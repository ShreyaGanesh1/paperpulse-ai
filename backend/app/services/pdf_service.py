"""PDF text extraction helpers built on the pure-Python pypdf library."""

from dataclasses import dataclass
from io import BytesIO

from pypdf import PdfReader


class PdfExtractionError(ValueError):
    """Raised when uploaded bytes cannot be read as a usable PDF."""


@dataclass
class ExtractedPage:
    """Text extracted from a single page, using a one-based page number."""

    page_number: int
    text: str


@dataclass
class PdfExtractionResult:
    """Text and basic counts extracted from a PDF document."""

    pages: list[ExtractedPage]
    total_pages: int
    total_words: int
    extracted_text: str


def extract_pdf_text(pdf_bytes: bytes) -> PdfExtractionResult:
    """Extract text from every page of a PDF held in memory."""
    if not pdf_bytes:
        raise PdfExtractionError("The uploaded file is empty and is not a readable PDF.")

    try:
        # PdfReader reads from this in-memory stream; no uploaded file is saved.
        with BytesIO(pdf_bytes) as pdf_stream:
            reader = PdfReader(pdf_stream, strict=False)
            if reader.is_encrypted:
                raise PdfExtractionError(
                    "The uploaded PDF is password-protected and cannot be read."
                )

            pages = [
                ExtractedPage(
                    page_number=index + 1,
                    text=page.extract_text() or "",
                )
                for index, page in enumerate(reader.pages)
            ]

        extracted_text = "\n\n".join(page.text for page in pages).strip()
        return PdfExtractionResult(
            pages=pages,
            total_pages=len(pages),
            total_words=len(extracted_text.split()),
            extracted_text=extracted_text,
        )
    except PdfExtractionError:
        raise
    except Exception as exc:
        # Keep parser details internal; the API returns a safe, useful message.
        raise PdfExtractionError(
            "The uploaded file is not a valid readable PDF."
        ) from exc
