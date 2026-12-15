# PaperPulse AI

### Transformer-Based Intelligent Document Summarization

PaperPulse AI is an AI-powered document summarization application that transforms lengthy documents into concise, meaningful summaries and key insights using Natural Language Processing and Transformer-based models.

## Features

- PDF document upload and text extraction
- AI-powered document summarization
- Adjustable summary length
- Key insights extraction
- Simplification of complex text
- Summary export and download

## Tech Stack

- React
- TypeScript
- Tailwind CSS
- Python
- FastAPI
- Hugging Face Transformers
- PyTorch
- NLTK
- PyMuPDF

## Project Structure

- frontend/ - Web application and user interface
- backend/ - API, document processing and AI summarization

## Project Status

PDF uploads now run through text extraction, cleanup, heading detection and overlap-aware chunking. The API keeps the generated chunks in a bounded in-process store (up to 100 most recent documents); data is cleared when the backend restarts. No database was present in the existing project, so this stage does not add one.

## Text processing and chunks (Day 5)

The upload endpoint preserves its extracted text and page fields and also returns a `document_id` and `chunk_count`. Extracted text is normalized for whitespace and control characters while preserving paragraph breaks. Numbered and common named headings create section boundaries. The default chunk size is 1,000 characters with 150 characters of overlap; oversized paragraphs split on sentence boundaries where possible. Page numbers refer to the source page where the section begins.

Each chunk has `chunk_id`, `document_id`, zero-based `chunk_index`, `text`, nullable `section_title`, nullable `page_number`, `character_count`, and `source_filename`.

### API

- `POST /api/documents/extract` — upload a PDF, extract and process its text. Multipart field: `file`.
- `GET /api/documents/{document_id}/chunks` — return chunks in index order with metadata. Unknown IDs return 404; known documents with no text return an empty list.

Run the backend from `backend/` with `uvicorn main:app --reload`. Install dependencies with `pip install -r requirements.txt`. Run backend tests from the repository root with `python -m pytest backend/tests`.

Run frontend checks from `frontend/` with `npm run lint` and `npm run build`. Set `VITE_API_BASE_URL` to override the default API origin (`http://localhost:8000`).

## Author

Shreya Ganesh
