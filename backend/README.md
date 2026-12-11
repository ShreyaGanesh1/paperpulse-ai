# PaperPulse AI backend

## Run the API

From the project root, start the development server with:

```powershell
.\backend\.venv312\Scripts\python.exe -m pip install -r backend\requirements.txt
.\backend\.venv312\Scripts\python.exe -m uvicorn main:app --reload --app-dir backend
```

## Extract text from a PDF

`POST /api/documents/extract` accepts one `file` field as multipart form data.
PDF text is parsed in memory with pypdf, without native DLL extensions, and
uploads are limited to 10 MB. The response includes
the filename, page and word counts, full extracted text, page-wise text, and a
status of `success` or `no_text` for a valid PDF without extractable text.
Invalid PDFs receive a `422` response; non-PDF filenames receive `415`, and
oversized uploads receive `413`.

Example from PowerShell using curl:

```powershell
curl.exe -X POST http://127.0.0.1:8000/api/documents/extract -F "file=@sample.pdf"
```

## Run backend tests

From the project root:

```powershell
.\backend\.venv312\Scripts\python.exe -m pytest backend\tests
```
