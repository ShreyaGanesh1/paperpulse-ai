"""RAG assistant endpoint."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.chunk_store import document_exists
from app.services.embedding_service import EmbeddingError
from app.services.llm_service import LLMError
from app.services.rag_service import RAGInputError, answer_question
from app.services.vector_store import vector_store

router = APIRouter(prefix="/api/assistant", tags=["assistant"])


class QuestionRequest(BaseModel):
    question: str
    top_k: int | None = Field(default=None, ge=1, le=10)
    document_id: str | None = None


@router.post("/ask")
def ask_question(request: QuestionRequest) -> dict[str, object]:
    """Answer a question from one document or all indexed documents."""
    if not request.question.strip():
        raise HTTPException(status_code=422, detail="Question cannot be empty.")
    if request.document_id:
        if not document_exists(request.document_id):
            raise HTTPException(status_code=404, detail="Document not found.")
        if vector_store.count(request.document_id) == 0:
            raise HTTPException(status_code=409, detail="This document has not been indexed for semantic search.")
    elif vector_store.count() == 0:
        raise HTTPException(status_code=409, detail="No indexed documents are available. Index a document before asking questions.")

    try:
        return answer_question(request.question, request.top_k, request.document_id)
    except RAGInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except EmbeddingError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except LLMError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
