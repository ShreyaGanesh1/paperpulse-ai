"""RAG assembly, citation, provider handling and assistant API tests."""

import sys
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services import embedding_service, llm_service
from app.services.chunk_store import process_document
from app.services.indexing_service import index_document, search_chunks
from app.services.llm_service import LLMConfig, LLMError, MissingAPIKeyError
from app.services.rag_service import INSUFFICIENT_ANSWER, RAGInputError, answer_question, build_context
from app.services.vector_store import SQLiteVectorStore
from main import app

client = TestClient(app)


def source(**changes):
    base = {
        "document_id": "doc-1", "chunk_id": "doc-1:0", "chunk_index": 0,
        "text": "The study included 42 participants.", "section_title": "Methods",
        "page_number": 3, "source_filename": "study.pdf", "score": 0.86,
    }
    return base | changes


def test_llm_configuration_reads_environment_and_reports_missing_key(monkeypatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingAPIKeyError):
        LLMConfig.from_env()
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://example.test/v1/")
    config = LLMConfig.from_env()
    assert config.api_key == "test-key"
    assert config.model == "test-model"
    assert config.base_url == "https://example.test/v1"


def test_llm_request_sends_system_and_user_prompts(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    captured = {}

    class Response:
        status_code = 200

        def raise_for_status(self):
            return None

        def json(self):
            return {"choices": [{"message": {"content": "Supported answer [S1]."}}]}

    def post(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return Response()

    monkeypatch.setattr(llm_service.httpx, "post", post)
    answer = llm_service.generate_answer("system rules", "retrieved context")
    assert answer == "Supported answer [S1]."
    assert captured["json"]["messages"][0]["content"] == "system rules"
    assert captured["json"]["messages"][1]["content"] == "retrieved context"
    assert captured["url"].endswith("/chat/completions")


def test_provider_timeout_and_rate_limit_are_reported(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setattr(llm_service.httpx, "post", lambda *args, **kwargs: (_ for _ in ()).throw(httpx.TimeoutException("late")))
    with pytest.raises(LLMError) as timeout:
        llm_service.generate_answer("system", "user")
    assert timeout.value.status_code == 504

    class RateLimited:
        status_code = 429

    monkeypatch.setattr(llm_service.httpx, "post", lambda *args, **kwargs: RateLimited())
    with pytest.raises(LLMError) as limited:
        llm_service.generate_answer("system", "user")
    assert limited.value.status_code == 429


def test_context_assembly_keeps_metadata_and_respects_limit() -> None:
    context, included = build_context([source(), source(chunk_id="doc-1:1", page_number=None)], 110)
    assert len(context) <= 110
    assert included[0]["citation"] == "[S1]"
    assert "page=3" in context
    assert len(included) == 1


def test_rag_filters_results_builds_supported_citations_and_document_filter(monkeypatch) -> None:
    calls = {}

    def retrieve(query, top_k, document_id):
        calls["retrieval"] = (query, top_k, document_id)
        return [source(), source(chunk_id="other", text="Low relevance", score=0.1)]

    def generate(system_prompt, user_prompt):
        calls["prompts"] = (system_prompt, user_prompt)
        return "The study included 42 participants [S1]. Unsupported label [S8]."

    monkeypatch.setenv("RAG_MIN_RELEVANCE", "0.5")
    result = answer_question("How many participants?", 3, "doc-1", retrieve=retrieve, generate=generate)
    assert calls["retrieval"] == ("How many participants?", 3, "doc-1")
    assert "Never invent facts" in calls["prompts"][0]
    assert "Low relevance" not in calls["prompts"][1]
    assert "The study included 42 participants [S1]. Unsupported label ." == result["answer"]
    assert result["sources"] == [{
        "citation": "[S1]", "document_id": "doc-1", "filename": "study.pdf", "chunk_id": "doc-1:0",
        "chunk_index": 0, "section_title": "Methods", "page_number": 3,
        "relevance_score": 0.86, "text": "The study included 42 participants.",
    }]


def test_day6_semantic_search_feeds_relevant_chunks_into_rag(tmp_path, monkeypatch) -> None:
    class FakeEmbeddings:
        def embed(self, texts):
            for text in texts:
                vector = [0.0] * 384
                vector[0 if "cat" in text.lower() else 1] = 1.0
                yield vector

    monkeypatch.setattr(embedding_service, "_model", FakeEmbeddings())
    monkeypatch.setenv("RAG_MIN_RELEVANCE", "0.2")
    cat_id, _ = process_document("cat-study.pdf", [(4, "Cats are mammals and communicate by purring.")])
    bird_id, _ = process_document("bird-study.pdf", [(8, "Birds migrate and use feathers for flight.")])
    store = SQLiteVectorStore(tmp_path / "rag.sqlite3")
    index_document(cat_id, store)
    index_document(bird_id, store)
    answer = answer_question(
        "What do cats do?", document_id=cat_id,
        retrieve=lambda query, top_k, document_id: search_chunks(query, top_k, document_id, store),
        generate=lambda system, user: "Cats communicate by purring [S1].",
    )
    assert answer["status"] == "answered"
    assert answer["sources"][0]["filename"] == "cat-study.pdf"
    assert answer["sources"][0]["page_number"] == 4


def test_empty_retrieval_does_not_call_llm_and_missing_key_is_explicit(monkeypatch) -> None:
    def should_not_generate(*args):
        raise AssertionError("LLM must not be called with no relevant context")

    empty = answer_question("What happened?", retrieve=lambda *args: [], generate=should_not_generate)
    assert empty["answer"] == INSUFFICIENT_ANSWER
    assert empty["sources"] == []

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(MissingAPIKeyError):
        answer_question("How many?", retrieve=lambda *args: [source()])


def test_invalid_rag_questions_and_context_limit(monkeypatch) -> None:
    with pytest.raises(RAGInputError):
        answer_question("   ")
    with pytest.raises(RAGInputError):
        answer_question("x" * 2001)
    with pytest.raises(RAGInputError):
        answer_question("question", top_k=11)
    monkeypatch.setenv("RAG_MAX_CONTEXT_CHARS", "20")
    context, included = build_context([source()], 20)
    assert context == "" and included == []


def test_assistant_api_validates_document_index_and_returns_citations(monkeypatch) -> None:
    document_id, _ = process_document("asked.pdf", [(2, "Results show improvement.")])
    monkeypatch.setattr("app.api.assistant.vector_store.count", lambda doc_id=None: 1)
    monkeypatch.setattr("app.api.assistant.answer_question", lambda question, top_k, doc_id: {
        "answer": "Improvement was observed [S1].", "sources": [{**source(document_id=doc_id), "filename": "asked.pdf"}],
        "retrieved_count": 1, "status": "answered",
    })
    response = client.post("/api/assistant/ask", json={"question": "What changed?", "document_id": document_id})
    assert response.status_code == 200
    assert response.json()["sources"][0]["filename"] == "asked.pdf"
    assert response.json()["sources"][0]["page_number"] == 3
    assert client.post("/api/assistant/ask", json={"question": " "}).status_code == 422
    assert client.post("/api/assistant/ask", json={"question": "Q", "document_id": "missing"}).status_code == 404
    monkeypatch.setattr("app.api.assistant.vector_store.count", lambda doc_id=None: 0)
    assert client.post("/api/assistant/ask", json={"question": "Q"}).status_code == 409


def test_assistant_api_maps_llm_provider_error(monkeypatch) -> None:
    monkeypatch.setattr("app.api.assistant.vector_store.count", lambda doc_id=None: 1)

    def fail(*args):
        raise LLMError("Provider timed out.", 504)

    monkeypatch.setattr("app.api.assistant.answer_question", fail)
    response = client.post("/api/assistant/ask", json={"question": "What is in this paper?"})
    assert response.status_code == 504
    assert response.json()["detail"] == "Provider timed out."
