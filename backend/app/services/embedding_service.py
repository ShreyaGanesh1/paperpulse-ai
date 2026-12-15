"""Lazy ONNX adapter for configurable, normalized text embeddings."""

from __future__ import annotations

import json
import os
from collections.abc import Iterable
from pathlib import Path

MODEL_NAME = os.getenv("PAPERPULSE_EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2")
EMBEDDING_DIMENSIONS = int(os.getenv("PAPERPULSE_EMBEDDING_DIMENSIONS", "384"))
MODEL_REPOSITORY = os.getenv("PAPERPULSE_ONNX_MODEL_REPOSITORY", "Qdrant/all-MiniLM-L6-v2-onnx")
_model = None


class EmbeddingError(RuntimeError):
    """Raised when the configured embedding model cannot embed text."""


class OnnxTextEmbedding:
    """Direct ONNX Runtime inference without PyTorch or FastEmbed extensions."""

    def __init__(self, repository: str):
        import numpy as np
        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from tokenizers import Tokenizer

        cache = Path(hf_hub_download(repo_id=repository, filename="model.onnx")).parent
        for filename in ("tokenizer.json", "config.json"):
            hf_hub_download(repo_id=repository, filename=filename)
        tokenizer_path = cache / "tokenizer.json"
        config_path = cache / "config.json"
        self.tokenizer = Tokenizer.from_file(str(tokenizer_path))
        config = json.loads(config_path.read_text(encoding="utf-8"))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(
            pad_id=int(config.get("pad_token_id", 0)),
            pad_token="[PAD]",
            direction="right",
        )
        self.session = ort.InferenceSession(str(cache / "model.onnx"), providers=["CPUExecutionProvider"])
        self.input_names = {item.name for item in self.session.get_inputs()}
        self.np = np

    def embed(self, texts: list[str]):
        encodings = self.tokenizer.encode_batch(texts)
        ids = self.np.asarray([encoding.ids for encoding in encodings], dtype=self.np.int64)
        mask = self.np.asarray([encoding.attention_mask for encoding in encodings], dtype=self.np.int64)
        inputs = {"input_ids": ids}
        if "attention_mask" in self.input_names:
            inputs["attention_mask"] = mask
        if "token_type_ids" in self.input_names:
            inputs["token_type_ids"] = self.np.zeros_like(ids)
        hidden = self.session.run(None, inputs)[0]
        weights = mask[:, :, None].astype(self.np.float32)
        pooled = (hidden * weights).sum(axis=1) / self.np.maximum(weights.sum(axis=1), 1e-9)
        return pooled


def _get_model():
    global _model
    if _model is None:
        try:
            _model = OnnxTextEmbedding(repository=MODEL_REPOSITORY)
        except Exception as exc:
            raise EmbeddingError(
                f"Could not load embedding model '{MODEL_NAME}'. Check model download access and configuration."
            ) from exc
    return _model


def embed_texts(texts: Iterable[str]) -> list[list[float]]:
    """Embed non-empty strings as finite, unit-normalized vectors."""
    items = list(texts)
    if not items:
        return []
    if any(not isinstance(text, str) for text in items):
        raise ValueError("All embedding inputs must be strings.")
    if any(not text.strip() for text in items):
        raise ValueError("Embedding input text cannot be empty.")
    try:
        vectors = [list(map(float, vector)) for vector in _get_model().embed(items)]
    except EmbeddingError:
        raise
    except Exception as exc:
        raise EmbeddingError("The embedding model failed to encode text.") from exc
    if len(vectors) != len(items):
        raise EmbeddingError("The embedding model returned an unexpected number of vectors.")
    normalized: list[list[float]] = []
    for vector in vectors:
        if len(vector) != EMBEDDING_DIMENSIONS:
            raise EmbeddingError(f"Expected {EMBEDDING_DIMENSIONS}-dimension embeddings.")
        norm = sum(value * value for value in vector) ** 0.5
        if norm == 0 or not all(map(lambda value: abs(value) < float("inf"), vector)):
            raise EmbeddingError("The embedding model returned an invalid vector.")
        normalized.append([value / norm for value in vector])
    return normalized


def embed_text(text: str) -> list[float]:
    """Embed one non-empty string."""
    return embed_texts([text])[0]
