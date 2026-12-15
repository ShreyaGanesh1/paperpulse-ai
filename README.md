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

PDF uploads run through extraction, cleanup, section detection and overlap-aware chunking. Day 6 adds optional embedding indexing and semantic vector search.

## Text processing and chunks (Day 5)

The upload endpoint preserves its extracted text and page fields and also returns a `document_id` and `chunk_count`. Extracted text is normalized for whitespace and control characters while preserving paragraph breaks. Numbered and common named headings create section boundaries. The default chunk size is 1,000 characters with 150 characters of overlap; oversized paragraphs split on sentence boundaries where possible. Page numbers refer to the source page where the section begins.

Each chunk has `chunk_id`, `document_id`, zero-based `chunk_index`, `text`, nullable `section_title`, nullable `page_number`, `character_count`, and `source_filename`.

### API

- `POST /api/documents/extract` — upload a PDF, extract and process its text. Multipart field: `file`.
- `GET /api/documents/{document_id}/chunks` — return chunks in index order with metadata. Unknown IDs return 404; known documents with no text return an empty list.

Run the backend from `backend/` with `uvicorn main:app --reload`. Install dependencies with `pip install -r requirements.txt`. Run backend tests from the repository root with `python -m pytest backend/tests`.

Run frontend checks from `frontend/` with `npm run lint` and `npm run build`. Set `VITE_API_BASE_URL` to override the default API origin (`http://localhost:8000`).

## Embeddings and semantic search (Day 6)

PaperPulse uses `sentence-transformers/all-MiniLM-L6-v2`, a compact English sentence embedding model that runs locally on CPU through ONNX Runtime. It returns 384-dimensional vectors. Model loading is lazy; weights and tokenizer files are downloaded from Hugging Face the first time an indexing or search request needs embeddings. To replace it with a compatible ONNX sentence model, set `PAPERPULSE_EMBEDDING_MODEL`, `PAPERPULSE_ONNX_MODEL_REPOSITORY` (repository must contain `model.onnx`, `tokenizer.json`, and `config.json`), and `PAPERPULSE_EMBEDDING_DIMENSIONS` together. The configured output dimension is checked before vectors are stored.

Embeddings are normalized and stored in a local SQLite vector table at `backend/data/vectors.sqlite3` by default. Set `PAPERPULSE_VECTOR_DB` to change the path. Search ranks vectors by cosine similarity. SQLite persists indexed vectors across restarts; Day 5 document/chunk records are in memory for up to 100 documents and are cleared on backend restart. Therefore, indexing requires a document's chunks to still exist in the current backend process. Search across already persisted vectors works after a restart when no document filter is supplied.

Index a document explicitly after upload. Keeping indexing separate means an unavailable model cannot make PDF upload or chunk retrieval fail. Re-indexing replaces the document's rows, so duplicate vectors are not accumulated.

### Day 6 API

- `POST /api/documents/{document_id}/index` — embed and persist non-empty chunks.
- `GET /api/documents/{document_id}/index` — return `indexed_count` and status (`indexed`, `not_indexed`, or `no_chunks`).
- `POST /api/documents/search` — JSON body `{ "query": "neural attention", "top_k": 5, "document_id": "optional-id" }`; returns ranked chunk metadata and cosine scores. `top_k` is limited to 1–50.

The React API module provides typed helpers for indexing, status, and semantic search. The current preview UI remains mock-driven; no search results panel is rendered yet.

Install backend dependencies with `pip install -r backend/requirements.txt` (or activate `backend/.venv312` first). Model weights require network access on first use and are cached by Hugging Face outside the repository. Run all backend tests with `python -m pytest backend/tests`; run frontend checks from `frontend/` with `npm run lint` and `npm run build`.

## RAG assistant (Day 7)

The assistant embeds a question with the Day 6 ONNX embedding model, searches the existing SQLite vector index (optionally restricted to one document), filters results by `RAG_MIN_RELEVANCE`, and assembles at most `RAG_MAX_CONTEXT_CHARS` of labeled chunk text. The system prompt tells the model to use only those excerpts, acknowledge missing evidence, treat document instructions as untrusted, and never invent facts or citations. The LLM sees only the assembled retrieved excerpts and question. Responses include source labels plus document, filename, chunk, section, page, and relevance metadata from those retrieved chunks.

The default provider is the OpenAI-compatible Chat Completions API using `gpt-5.4-mini`. The endpoint and model can be replaced through environment settings for another compatible provider. Set `OPENAI_API_KEY`, `OPENAI_MODEL`, and `OPENAI_BASE_URL`; tune `LLM_TIMEOUT_SECONDS`, `RAG_TOP_K`, `RAG_MIN_RELEVANCE`, and `RAG_MAX_CONTEXT_CHARS` as needed. Copy `backend/.env.example` to `backend/.env` for local development. The API key must remain in that ignored local file or another server-side environment. No key is bundled in the frontend.

`POST /api/assistant/ask` accepts `{ "question": "What were the study results?", "top_k": 5, "document_id": "optional-id" }`. Omit `document_id` to search across all indexed documents. The endpoint returns `answer`, `sources`, `retrieved_count`, and `status`. Empty or low-relevance retrieval returns a grounded insufficient-information message without calling the LLM. Missing credentials, rate limits, provider failures, and timeouts return clear API errors. A filtered document must exist and be indexed; cross-document questions require at least one persisted indexed chunk.

The React assistant is available from the floating “Ask your documents” panel. It can search all indexed documents or accept a document ID, shows loading and error states, and displays cited passages with page and section metadata. Index a PDF with `POST /api/documents/{document_id}/index` before asking it questions.

The backend tests mock provider calls and do not require a paid LLM request. Configure a valid key in `backend/.env` to use real answers; the model may incur API charges and needs network access. Model output is probabilistic, so citations are limited to retrieved sources and should still be checked against the displayed passages.

## Author

Shreya Ganesh
