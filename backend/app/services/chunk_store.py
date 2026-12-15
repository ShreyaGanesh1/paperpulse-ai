"""Bounded in-process chunk storage for the current API architecture."""

from __future__ import annotations

from uuid import uuid4

from app.services.text_processing import (
    DEFAULT_CHUNK_OVERLAP,
    DEFAULT_CHUNK_SIZE,
    chunk_section,
    clean_text,
    identify_sections,
)

MAX_DOCUMENTS = 100
_documents: dict[str, dict[str, object]] = {}
_chunks: dict[str, list[dict[str, object]]] = {}
_document_texts: dict[str, str] = {}


def process_document(filename: str, pages: list[tuple[int, str]]) -> tuple[str, list[dict[str, object]]]:
    """Clean, section, chunk and index a PDF's pages in memory."""
    cleaned_pages = [(number, clean_text(text)) for number, text in pages]
    extracted = "\n\n".join(text for _, text in cleaned_pages if text)
    sections = identify_sections(extracted, cleaned_pages)
    document_id = str(uuid4())
    result: list[dict[str, object]] = []
    for section in sections:
        for content in chunk_section(section.text, DEFAULT_CHUNK_SIZE, DEFAULT_CHUNK_OVERLAP):
            index = len(result)
            result.append({
                "chunk_id": f"{document_id}:{index}",
                "document_id": document_id,
                "chunk_index": index,
                "text": content,
                "section_title": section.title,
                "page_number": section.page_number,
                "character_count": len(content),
                "source_filename": filename,
            })
    _documents[document_id] = {
        "document_id": document_id,
        "source_filename": filename,
        "chunk_count": len(result),
        "total_pages": len(pages),
        "summary_status": "not_generated",
        "summary_mode": None,
        "summary_points": [],
    }
    _chunks[document_id] = result
    _document_texts[document_id] = extracted
    if len(_documents) > MAX_DOCUMENTS:
        oldest = next(iter(_documents))
        _documents.pop(oldest, None)
        _chunks.pop(oldest, None)
        _document_texts.pop(oldest, None)
    return document_id, result


def get_chunks(document_id: str) -> list[dict[str, object]] | None:
    """Return indexed chunks, or None when the document ID is unknown."""
    return _chunks.get(document_id)


def document_exists(document_id: str) -> bool:
    return document_id in _documents


def get_document(document_id: str) -> dict[str, object] | None:
    """Return the in-memory metadata for one uploaded document."""
    document = _documents.get(document_id)
    return dict(document) if document is not None else None


def list_documents() -> list[dict[str, object]]:
    """Return recent documents first for the document library."""
    return [dict(document) for document in reversed(list(_documents.values()))]


def get_document_text(document_id: str) -> str | None:
    """Return cleaned full-document text for summarization."""
    return _document_texts.get(document_id)


def save_document_summary(document_id: str, points: list[str], mode: str) -> None:
    """Store summary metadata in the current in-memory document record."""
    document = _documents.get(document_id)
    if document is not None:
        document["summary_points"] = points[:10]
        document["summary_mode"] = mode
        document["summary_status"] = "ready" if points else "no_text"
