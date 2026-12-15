"""Persistent, local cosine vector store backed by SQLite."""

from __future__ import annotations

import json
import math
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DEFAULT_DB = Path(__file__).resolve().parents[2] / "data" / "vectors.sqlite3"


class SQLiteVectorStore:
    """Small local vector index; cosine scoring is computed in Python."""

    def __init__(self, db_path: str | Path | None = None):
        self.db_path = Path(db_path or os.getenv("PAPERPULSE_VECTOR_DB", str(DEFAULT_DB)))
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute("""CREATE TABLE IF NOT EXISTS vectors (
                chunk_id TEXT PRIMARY KEY,
                document_id TEXT NOT NULL,
                vector_json TEXT NOT NULL,
                metadata_json TEXT NOT NULL
            )""")
            connection.execute("CREATE INDEX IF NOT EXISTS idx_vectors_document ON vectors(document_id)")

    @contextmanager
    def _connect(self):
        """Open a transaction and always release its SQLite handle."""
        connection = sqlite3.connect(self.db_path)
        try:
            with connection:
                yield connection
        finally:
            connection.close()

    def replace_document(self, document_id: str, records: list[dict[str, object]]) -> None:
        """Atomically replace the indexed vectors for one document."""
        with self._connect() as connection:
            connection.execute("DELETE FROM vectors WHERE document_id = ?", (document_id,))
            connection.executemany(
                "INSERT INTO vectors(chunk_id, document_id, vector_json, metadata_json) VALUES (?, ?, ?, ?)",
                [(str(row["chunk_id"]), document_id, json.dumps(row["embedding"]), json.dumps(row["metadata"])) for row in records],
            )

    def count(self, document_id: str | None = None) -> int:
        with self._connect() as connection:
            if document_id:
                return connection.execute("SELECT COUNT(*) FROM vectors WHERE document_id = ?", (document_id,)).fetchone()[0]
            return connection.execute("SELECT COUNT(*) FROM vectors").fetchone()[0]

    def search(self, query_vector: list[float], top_k: int, document_id: str | None = None) -> list[dict[str, object]]:
        """Return nearest vectors ordered by cosine similarity."""
        if not query_vector or not any(query_vector):
            return []
        query_norm = math.sqrt(sum(value * value for value in query_vector))
        sql = "SELECT chunk_id, document_id, vector_json, metadata_json FROM vectors"
        params: tuple[object, ...] = ()
        if document_id:
            sql += " WHERE document_id = ?"
            params = (document_id,)
        with self._connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        matches = []
        for chunk_id, stored_document_id, raw_vector, raw_metadata in rows:
            vector = json.loads(raw_vector)
            if len(vector) != len(query_vector):
                continue
            score = sum(a * b for a, b in zip(query_vector, vector)) / query_norm
            matches.append({**json.loads(raw_metadata), "chunk_id": chunk_id, "document_id": stored_document_id, "score": score})
        matches.sort(key=lambda match: float(match["score"]), reverse=True)
        return matches[:top_k]


vector_store = SQLiteVectorStore()
