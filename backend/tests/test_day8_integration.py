"""End-to-end API integration from PDF extraction through mocked RAG response."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.indexing_service import index_document as real_index_document, search_chunks
from app.services.rag_service import answer_question as real_answer_question
from app.services.vector_store import SQLiteVectorStore
from main import app
from tests.test_pdf_extraction import make_pdf

client = TestClient(app)


def test_document_library_upload_index_and_assistant_pipeline(tmp_path, monkeypatch) -> None:
    store = SQLiteVectorStore(tmp_path / "e2e-vectors.sqlite3")

    def fake_embeddings(texts):
        vectors = []
        for _ in texts:
            vector = [0.0] * 384
            vector[0] = 1.0
            vectors.append(vector)
        return vectors

    monkeypatch.setattr("app.services.indexing_service.embed_texts", fake_embeddings)
    monkeypatch.setattr("app.api.documents.index_document", lambda document_id: real_index_document(document_id, store))
    monkeypatch.setattr("app.api.documents.get_index_status", lambda document_id: {
        "document_id": document_id,
        "indexed_count": store.count(document_id),
        "status": "indexed" if store.count(document_id) else "not_indexed",
    })
    monkeypatch.setattr("app.api.assistant.vector_store", store)
    monkeypatch.setattr("app.api.assistant.answer_question", lambda question, top_k, document_id: real_answer_question(
        question,
        top_k,
        document_id,
        retrieve=lambda query, count, selected_id: search_chunks(query, count, selected_id, store),
        generate=lambda system, user: "The report found improved recall [S1].",
    ))

    uploaded = client.post(
        "/api/documents/extract",
        files={"file": ("research.pdf", make_pdf(["Results: The experiment found improved recall across the test set."]), "application/pdf")},
    )
    assert uploaded.status_code == 200
    document_id = uploaded.json()["document_id"]
    assert uploaded.json()["chunk_count"] >= 1

    library = client.get("/api/documents")
    assert library.status_code == 200
    assert any(document["document_id"] == document_id for document in library.json()["documents"])

    detail = client.get(f"/api/documents/{document_id}")
    assert detail.status_code == 200
    assert detail.json()["source_filename"] == "research.pdf"
    chunks = client.get(f"/api/documents/{document_id}/chunks").json()["chunks"]
    assert chunks[0]["page_number"] == 1

    indexed = client.post(f"/api/documents/{document_id}/index")
    assert indexed.status_code == 200
    assert indexed.json()["indexed_count"] == len(chunks)
    assert client.get(f"/api/documents/{document_id}/index").json()["status"] == "indexed"

    answer = client.post("/api/assistant/ask", json={"question": "What did the experiment find?", "document_id": document_id})
    assert answer.status_code == 200
    payload = answer.json()
    assert payload["answer"] == "The report found improved recall [S1]."
    assert payload["sources"][0]["filename"] == "research.pdf"
    assert payload["sources"][0]["page_number"] == 1
    assert payload["sources"][0]["chunk_id"] == chunks[0]["chunk_id"]


def test_upload_to_ten_point_summary_needs_no_embedding_model(monkeypatch) -> None:
    from app.services.llm_service import LLMError

    def no_llm(*args):
        raise LLMError("no API key configured", 503)

    monkeypatch.setattr("app.services.summarizer_service.generate_answer", no_llm)
    upload = client.post(
        "/api/documents/extract",
        files={"file": ("project.pdf", make_pdf(["The project evaluated a new method. Results showed reliable performance improvement across the test cases."]), "application/pdf")},
    )
    document_id = upload.json()["document_id"]
    response = client.post(f"/api/documents/{document_id}/summary", json={"max_points": 10})
    assert response.status_code == 200
    result = response.json()
    assert result["mode"] == "extractive"
    assert 1 <= result["point_count"] <= 10
    assert all("chunk" not in point.lower() for point in result["points"])
    listed = client.get("/api/documents").json()["documents"]
    saved = next(document for document in listed if document["document_id"] == document_id)
    assert saved["summary_status"] == "ready"
    assert len(saved["summary_points"]) <= 10


def test_document_detail_and_chunk_routes_report_missing_ids() -> None:
    assert client.get("/api/documents/not-a-document").status_code == 404
    assert client.get("/api/documents/not-a-document/chunks").status_code == 404


def test_cors_allows_local_vite_origins() -> None:
    response = client.options(
        "/api/documents",
        headers={
            "Origin": "http://127.0.0.1:5173",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:5173"


def test_empty_library_response_shape(monkeypatch) -> None:
    monkeypatch.setattr("app.services.chunk_store._documents", {})
    monkeypatch.setattr("app.services.chunk_store._chunks", {})
    response = client.get("/api/documents")
    assert response.status_code == 200
    assert response.json() == {"documents": [], "document_count": 0}
