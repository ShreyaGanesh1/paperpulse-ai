"""Document upload and extraction endpoints."""

from fastapi import APIRouter, File, HTTPException, UploadFile, status

from app.services.pdf_service import PdfExtractionError, extract_pdf_text
from app.services.chunk_store import get_chunks, process_document

router = APIRouter(prefix="/api/documents", tags=["documents"])
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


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
