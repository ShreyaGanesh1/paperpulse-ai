"""Embedding, persistent vector indexing, and semantic-search coverage."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import embedding_service
from app.services.chunk_store import process_document
from app.services.embedding_service import EmbeddingError, embed_text, embed_texts
from app.services.indexing_service import index_document, search_chunks
from app.services.vector_store import SQLiteVectorStore
from main import app

client = TestClient(app)


class TinyFakeModel:
    """Deterministic 384D vectors for fast tests without model downloads."""

    def embed(self, texts):
        for text in texts:
            vector = [0.0] * 384
            lowered = text.lower()
            vector[0 if "cat" in lowered or "feline" in lowered else 1] = 1.0
            yield vector


@pytest.fixture(autouse=True)
def fake_embedding_model(monkeypatch):
    monkeypatch.setattr(embedding_service, "_model", TinyFakeModel())


def test_embedding_initialization_is_lazy_and_configured(monkeypatch) -> None:
    created = []

    class FakeTextEmbedding(TinyFakeModel):
        def __init__(self, repository):
            created.append(repository)

    monkeypatch.setattr(embedding_service, "OnnxTextEmbedding", FakeTextEmbedding)
    monkeypatch.setattr(embedding_service, "_model", None)
    embed_text("cats")
    embed_text("felines")
    assert created == [embedding_service.MODEL_REPOSITORY]
    assert embedding_service.EMBEDDING_DIMENSIONS == 384


def test_embedding_batch_dimension_normalization_and_empty_handling() -> None:
    vectors = embed_texts(["one", "two"])
    assert len(vectors) == 2
    assert all(len(vector) == 384 for vector in vectors)
    assert sum(value * value for value in vectors[0]) == pytest.approx(1.0)
    assert embed_texts([]) == []
    with pytest.raises(ValueError):
        embed_texts(["  "])
    with pytest.raises(ValueError):
        embed_texts(["", "valid"])


def test_embedding_rejects_wrong_model_dimensions(monkeypatch) -> None:
    class WrongSize:
        def embed(self, texts):
            yield [1.0, 2.0]

    monkeypatch.setattr(embedding_service, "_model", WrongSize())
    with pytest.raises(EmbeddingError, match="384"):
        embed_text("bad vector")


def test_sqlite_vector_store_persists_and_replaces_document(tmp_path) -> None:
    path = tmp_path / "vectors.sqlite3"
    store = SQLiteVectorStore(path)
    store.replace_document("doc", [{"chunk_id": "c1", "embedding": [1.0, 0.0], "metadata": {"text": "cats"}}])
    store.replace_document("doc", [{"chunk_id": "c1", "embedding": [0.0, 1.0], "metadata": {"text": "birds"}}])
    reopened = SQLiteVectorStore(path)
    assert reopened.count("doc") == 1
    assert reopened.search([0.0, 1.0], 1)[0]["text"] == "birds"


def test_indexing_search_order_filter_and_duplicate_prevention(tmp_path) -> None:
    store = SQLiteVectorStore(tmp_path / "search.sqlite3")
    cat_doc, _ = process_document("cats.pdf", [(1, "Cats and felines are mammals.")])
    bird_doc, _ = process_document("birds.pdf", [(1, "Birds have feathers.")])

    first = index_document(cat_doc, store)
    again = index_document(cat_doc, store)
    index_document(bird_doc, store)
    assert first == again and first["indexed_count"] == 1
    assert store.count() == 2

    results = search_chunks("feline companions", top_k=2, store=store)
    assert [result["document_id"] for result in results] == [cat_doc, bird_doc]
    assert results[0]["score"] > results[1]["score"]
    assert results[0]["chunk_index"] == 0
    assert results[0]["source_filename"] == "cats.pdf"
    filtered = search_chunks("feathered animals", top_k=5, document_id=bird_doc, store=store)
    assert len(filtered) == 1 and filtered[0]["document_id"] == bird_doc
    assert search_chunks("cats", store=SQLiteVectorStore(tmp_path / "empty.sqlite3")) == []
    with pytest.raises(ValueError):
        search_chunks(" ", store=store)


def test_documents_without_chunks_index_as_empty(tmp_path) -> None:
    store = SQLiteVectorStore(tmp_path / "empty-doc.sqlite3")
    document_id, _ = process_document("blank.pdf", [(1, "")])
    result = index_document(document_id, store)
    assert result == {"document_id": document_id, "indexed_count": 0, "status": "no_chunks"}
    assert store.count(document_id) == 0


def test_index_and_search_api_responses(monkeypatch, tmp_path) -> None:
    store = SQLiteVectorStore(tmp_path / "api.sqlite3")
    document_id, _ = process_document("api.pdf", [(1, "Cats are mammals.")])
    monkeypatch.setattr("app.api.documents.index_document", lambda doc_id: index_document(doc_id, store))
    monkeypatch.setattr("app.api.documents.get_index_status", lambda doc_id: {"document_id": doc_id, "indexed_count": store.count(doc_id), "status": "indexed" if store.count(doc_id) else "not_indexed"})
    monkeypatch.setattr("app.api.documents.search_chunks", lambda query, top_k, doc_id: search_chunks(query, top_k, doc_id, store))

    assert client.post(f"/api/documents/{document_id}/index").json()["indexed_count"] == 1
    assert client.get(f"/api/documents/{document_id}/index").json()["status"] == "indexed"
    response = client.post("/api/documents/search", json={"query": "feline", "top_k": 1, "document_id": document_id})
    assert response.status_code == 200
    assert response.json()["results"][0]["source_filename"] == "api.pdf"
    assert client.post("/api/documents/search", json={"query": " "}).status_code == 422
    assert client.post("/api/documents/search", json={"query": "cats", "document_id": "missing"}).status_code == 404
    assert client.post("/api/documents/missing/index").status_code == 404
    assert client.get("/api/documents/missing/index").status_code == 404
