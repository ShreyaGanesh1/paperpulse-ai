"""Index Day 5 chunks into the persistent vector store."""

from __future__ import annotations

from app.services.chunk_store import get_chunks
from app.services.embedding_service import embed_texts
from app.services.vector_store import SQLiteVectorStore, vector_store


def index_document(document_id: str, store: SQLiteVectorStore = vector_store) -> dict[str, object] | None:
    """Generate and persist embeddings; return None for an unknown document."""
    chunks = get_chunks(document_id)
    if chunks is None:
        return None
    valid = [chunk for chunk in chunks if str(chunk.get("text", "")).strip()]
    vectors = embed_texts([str(chunk["text"]) for chunk in valid])
    records = [
        {"chunk_id": str(chunk["chunk_id"]), "embedding": vector,
         "metadata": {key: value for key, value in chunk.items() if key != "text"} | {"text": chunk["text"]}}
        for chunk, vector in zip(valid, vectors)
    ]
    store.replace_document(document_id, records)
    return {
        "document_id": document_id,
        "indexed_count": len(records),
        "status": "indexed" if records else "no_chunks",
    }


def get_index_status(document_id: str, store: SQLiteVectorStore = vector_store) -> dict[str, object]:
    """Report persisted vector count for a document ID."""
    count = store.count(document_id)
    return {"document_id": document_id, "indexed_count": count, "status": "indexed" if count else "not_indexed"}


def search_chunks(query: str, top_k: int = 5, document_id: str | None = None, store: SQLiteVectorStore = vector_store) -> list[dict[str, object]]:
    """Embed a natural language query and return cosine-ranked chunks."""
    if not query.strip():
        raise ValueError("Query cannot be empty.")
    if not 1 <= top_k <= 50:
        raise ValueError("top_k must be between 1 and 50.")
    vector = embed_texts([query])[0]
    return store.search(vector, top_k, document_id)
