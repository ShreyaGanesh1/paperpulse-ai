# PaperPulse AI

### PDF research workspace with grounded AI answers

PaperPulse AI is a React and FastAPI application for uploading research PDFs, inspecting extracted chunks, searching indexed text, and asking questions with citations to the source passages.

## Features

- PDF document upload and text extraction
- Document library with processing and indexing status
- PDF text extraction, cleaning, section detection, and overlapping chunks
- Semantic search over persistent local vectors
- Retrieval-augmented AI answers with source chunks and page references

## Tech Stack

- React
- TypeScript
- Tailwind CSS
- Python
- FastAPI
- ONNX Runtime and Tokenizers for local embeddings
- SQLite vector storage
- OpenAI-compatible Chat Completions API for answer generation

## Project Structure

- frontend/ - Web application and user interface
- backend/ - API, document processing and AI summarization

## Architecture and completed features (Days 1–8)

The React/TypeScript frontend calls the FastAPI backend through typed helpers in `frontend/src/services/api.ts`. The backend extracts PDFs with pypdf, cleans and chunks text, embeds chunks locally, stores vectors in SQLite, and uses cosine search to retrieve context for the RAG assistant. The browser contains no LLM credentials.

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

The frontend displays the real document library, chunk details, indexing state, and semantic search/assistant results.

Install backend dependencies with `pip install -r backend/requirements.txt` (or activate `backend/.venv312` first). Model weights require network access on first use and are cached by Hugging Face outside the repository. Run all backend tests with `python -m pytest backend/tests`; run frontend checks from `frontend/` with `npm run lint` and `npm run build`.

## RAG assistant (Day 7)

The assistant embeds a question with the Day 6 ONNX embedding model, searches the existing SQLite vector index (optionally restricted to one document), filters results by `RAG_MIN_RELEVANCE`, and assembles at most `RAG_MAX_CONTEXT_CHARS` of labeled chunk text. The system prompt tells the model to use only those excerpts, acknowledge missing evidence, treat document instructions as untrusted, and never invent facts or citations. The LLM sees only the assembled retrieved excerpts and question. Responses include source labels plus document, filename, chunk, section, page, and relevance metadata from those retrieved chunks.

The default provider is the OpenAI-compatible Chat Completions API using `gpt-5.4-mini`. The endpoint and model can be replaced through environment settings for another compatible provider. Set `OPENAI_API_KEY`, `OPENAI_MODEL`, and `OPENAI_BASE_URL`; tune `LLM_TIMEOUT_SECONDS`, `RAG_TOP_K`, `RAG_MIN_RELEVANCE`, and `RAG_MAX_CONTEXT_CHARS` as needed. Copy `backend/.env.example` to `backend/.env` for local development. The API key must remain in that ignored local file or another server-side environment. No key is bundled in the frontend.

`POST /api/assistant/ask` accepts `{ "question": "What were the study results?", "top_k": 5, "document_id": "optional-id" }`. Omit `document_id` to search across all indexed documents. The endpoint returns `answer`, `sources`, `retrieved_count`, and `status`. Empty or low-relevance retrieval returns a grounded insufficient-information message without calling the LLM. Missing credentials, rate limits, provider failures, and timeouts return clear API errors. A filtered document must exist and be indexed; cross-document questions require at least one persisted indexed chunk.

The React assistant is available in the workspace’s AI assistant tab. It can search all indexed documents or use one selected document, shows conversation messages and loading/error states, and displays cited passages with page and section metadata. The library indexes readable uploads automatically; use its Index button to retry a failed indexing request.

The backend tests mock provider calls and do not require a paid LLM request. Configure a valid key in `backend/.env` to use real answers; the model may incur API charges and needs network access. Model output is probabilistic, so citations are limited to retrieved sources and should still be checked against the displayed passages.

## Run PaperPulse locally (Day 8)

1. Copy `backend/.env.example` to `backend/.env`. Set `OPENAI_API_KEY` to enable live AI answers. `OPENAI_MODEL`, `OPENAI_BASE_URL`, `LLM_TIMEOUT_SECONDS`, and `FRONTEND_ORIGINS` are configurable there. Keep this local `.env` file private; it is ignored by Git.
2. In a terminal, install backend packages and start FastAPI:

   ```powershell
   cd backend
   pip install -r requirements.txt
   uvicorn main:app --reload
   ```

3. In a second terminal, optionally copy `frontend/.env.example` to `frontend/.env` and set `VITE_API_BASE_URL` if the backend is not at `http://localhost:8000`. Install and start the frontend:

   ```powershell
   cd frontend
   npm install
   npm run dev
   ```

4. Upload a PDF in the Document library. The backend extracts and chunks its text; the frontend then indexes the chunks. Open the AI assistant, choose the document or all indexed documents, and ask a question. Sources in each answer can be expanded to inspect the exact passage.

The library uses `GET /api/documents` to list documents and their index state, `GET /api/documents/{document_id}` for selected document details, and the existing chunks, index, and assistant routes for inspection and Q&A. Upload remains `POST /api/documents/extract` with a multipart `file` field.

The document library metadata and extracted chunks are in process memory (up to 100 documents) and disappear when the backend restarts. The SQLite vectors persist, but a document must be uploaded again before the current APIs can list it or use a document-specific filter. The browser has no automated test runner configured; backend API integration tests cover upload through mocked indexing and assistant response. Backend checks: `python -m pytest backend/tests` from the repository root. Frontend checks: `npm run lint` and `npm run build` from `frontend/` (the build includes TypeScript checks).

## Author

Shreya Ganesh
