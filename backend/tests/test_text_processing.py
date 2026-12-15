"""Text processing and chunk retrieval coverage."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.chunk_store import process_document
from app.services.text_processing import chunk_section, clean_text, identify_sections
from main import app
from tests.test_pdf_extraction import make_pdf

client = TestClient(app)


def test_clean_text_preserves_paragraphs_and_removes_controls() -> None:
    assert clean_text("  First\tline\x00\n\n\n Second!  ") == "First line\n\nSecond!"


def test_sections_find_numbered_and_named_headings_and_plain_text() -> None:
    sections = identify_sections("Intro text.\n\n1. Introduction\nBody.\n\n1.1 Scope\nMore.")
    assert [section.title for section in sections] == [None, "1. Introduction", "1.1 Scope"]
    assert sections[1].text == "Body."
    assert identify_sections("plain prose")[0].text == "plain prose"


def test_chunking_short_long_overlap_and_validation() -> None:
    assert chunk_section("short") == ["short"]
    long_text = "First sentence. " * 100
    chunks = chunk_section(long_text, 200, 40)
    assert len(chunks) > 1
    assert all(0 < len(chunk) <= 200 for chunk in chunks)
    assert any(chunks[i][-20:] in chunks[i + 1] for i in range(len(chunks) - 1))
    hard_chunks = chunk_section("x" * 850, 200, 40)
    assert all(len(chunk) <= 200 for chunk in hard_chunks)
    assert all(hard_chunks[i][-40:] == hard_chunks[i + 1][:40] for i in range(len(hard_chunks) - 1))
    assert chunk_section(" \n\n ") == []
    with pytest.raises(ValueError):
        chunk_section("text", 100, 100)


def test_metadata_and_chunk_retrieval() -> None:
    document_id, chunks = process_document("paper.pdf", [(3, "1. Results\n\n" + "Finding. " * 250)])
    assert chunks
    assert chunks[0] == {
        "chunk_id": f"{document_id}:0", "document_id": document_id, "chunk_index": 0,
        "text": chunks[0]["text"], "section_title": "1. Results", "page_number": 3,
        "character_count": len(chunks[0]["text"]), "source_filename": "paper.pdf",
    }
    response = client.get(f"/api/documents/{document_id}/chunks")
    assert response.status_code == 200
    assert response.json()["chunks"] == chunks
    assert [c["chunk_index"] for c in response.json()["chunks"]] == list(range(len(chunks)))


def test_upload_pipeline_returns_chunk_document_and_invalid_id_is_404() -> None:
    response = client.post("/api/documents/extract", files={"file": ("notes.pdf", make_pdf(["Short text"]), "application/pdf")})
    assert response.status_code == 200
    data = response.json()
    assert data["chunk_count"] == 1
    assert client.get(f"/api/documents/{data['document_id']}/chunks").json()["chunks"][0]["text"] == "Short text"
    assert client.get("/api/documents/not-a-document/chunks").status_code == 404


def test_empty_pdf_has_known_document_with_no_chunks() -> None:
    from tests.test_pdf_extraction import make_pdf
    response = client.post("/api/documents/extract", files={"file": ("blank.pdf", make_pdf([""]), "application/pdf")})
    assert response.status_code == 200
    data = response.json()
    assert data["chunk_count"] == 0
    assert client.get(f"/api/documents/{data['document_id']}/chunks").json()["chunks"] == []
