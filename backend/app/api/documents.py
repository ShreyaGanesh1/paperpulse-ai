"""Document upload and extraction endpoints."""

from fastapi import APIRouter, File, HTTPException, UploadFile, status
from pydantic import BaseModel, Field

from app.services.pdf_service import PdfExtractionError, extract_pdf_text
from app.services.chunk_store import (
    document_exists,
    get_chunks,
    get_document,
    get_document_text,
    list_documents,
    process_document,
    save_document_summary,
)
from app.services.embedding_service import EmbeddingError
from app.services.indexing_service import get_index_status, index_document, search_chunks
from app.services.summarizer_service import summarize_document

router = APIRouter(prefix="/api/documents", tags=["documents"])
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class SearchRequest(BaseModel):
    query: str
    top_k: int = Field(default=5, ge=1, le=50)
    document_id: str | None = None


class SummaryRequest(BaseModel):
    max_points: int = Field(default=10, ge=1, le=10)


@router.get("")
def retrieve_documents() -> dict[str, object]:
    """List documents available in this backend process, including index state."""
    documents = []
    for document in list_documents():
        indexing = get_index_status(str(document["document_id"]))
        documents.append({
            **document,
            "index_status": indexing["status"] if indexing["indexed_count"] else (
                "no_chunks" if document["chunk_count"] == 0 else "not_indexed"
            ),
            "indexed_count": indexing["indexed_count"],
        })
    return {"documents": documents, "document_count": len(documents)}


@router.get("/{document_id}")
def retrieve_document(document_id: str) -> dict[str, object]:
    """Return metadata and current indexing status for one document."""
    document = get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    indexing = get_index_status(document_id)
    return {
        **document,
        "index_status": indexing["status"] if indexing["indexed_count"] else (
            "no_chunks" if document["chunk_count"] == 0 else "not_indexed"
        ),
        "indexed_count": indexing["indexed_count"],
    }


@router.post("/{document_id}/summary")
def summarize_uploaded_document(
    document_id: str,
    request: SummaryRequest = SummaryRequest(),
) -> dict[str, object]:
    """Create up to ten main takeaways from the uploaded PDF's full extracted text."""
    document = get_document(document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found. Upload the PDF again to summarize it.")
    text = get_document_text(document_id) or ""
    try:
        result = summarize_document(text, request.max_points)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    points = list(result["points"])
    save_document_summary(document_id, points, str(result["mode"]))
    return {
        "document_id": document_id,
        "filename": document["source_filename"],
        "points": points[:10],
        "point_count": min(len(points), 10),
        "mode": result["mode"],
        "notice": result["notice"],
        "status": "success" if points else "no_text",
    }


@router.post("/extract")
async def extract_document(file: UploadFile = File(...)) -> dict[str, object]:
    """Extract page-wise text and counts from an uploaded PDF."""
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="Please upload a file with a .pdf extension.",
        )

    try:
        # Read one byte beyond the limit so oversized uploads can be rejected.
        contents = await file.read(MAX_UPLOAD_BYTES + 1)
    finally:
        await file.close()

    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="The PDF exceeds the 10 MB upload limit.",
        )

    try:
        result = extract_pdf_text(contents)
    except PdfExtractionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    document_id, chunks = process_document(
        filename,
        [(page.page_number, page.text) for page in result.pages],
    )
    return {
        "document_id": document_id,
        "filename": filename,
        "total_pages": result.total_pages,
        "total_words": result.total_words,
        "extracted_text": result.extracted_text,
        "pages": [
            {"page_number": page.page_number, "text": page.text}
            for page in result.pages
        ],
        "status": "success" if result.extracted_text else "no_text",
        "chunk_count": len(chunks),
    }


@router.get("/{document_id}/chunks")
def retrieve_document_chunks(document_id: str) -> dict[str, object]:
    """Return an uploaded document's chunks in index order."""
    chunks = get_chunks(document_id)
    if chunks is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    return {"document_id": document_id, "chunk_count": len(chunks), "chunks": chunks}


@router.post("/{document_id}/index")
def index_document_chunks(document_id: str) -> dict[str, object]:
    """Generate and persist embeddings for a document's chunks."""
    if not document_exists(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        result = index_document(document_id)
    except (EmbeddingError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result or {"document_id": document_id, "indexed_count": 0, "status": "no_chunks"}


@router.get("/{document_id}/index")
def document_index_status(document_id: str) -> dict[str, object]:
    """Report whether chunks are currently present in vector storage."""
    if not document_exists(document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    result = get_index_status(document_id)
    if not get_chunks(document_id):
        result["status"] = "no_chunks"
    return result


@router.post("/search")
def semantic_search(request: SearchRequest) -> dict[str, object]:
    """Search stored document chunks using cosine similarity."""
    if not request.query.strip():
        raise HTTPException(status_code=422, detail="Query cannot be empty.")
    if request.document_id and not document_exists(request.document_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        results = search_chunks(request.query, request.top_k, request.document_id)
    except (EmbeddingError, ValueError) as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"query": request.query, "top_k": request.top_k, "document_id": request.document_id,
            "result_count": len(results), "results": results}
