"""PaperPulse AI FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.documents import router as documents_router

app = FastAPI(
    title="PaperPulse AI API",
    description="Backend foundation for the PaperPulse AI document summarization app.",
    version="0.1.0",
)

# Allow the local Vite development server to call this API from the browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Keep document endpoints grouped in their API router.
app.include_router(documents_router)


@app.get("/")
def read_root() -> dict[str, str]:
    """Return a welcome message and the project name."""
    return {
        "message": "Welcome to the PaperPulse AI backend!",
        "project": "PaperPulse AI",
    }


@app.get("/health")
def health_check() -> dict[str, str]:
    """Report that the backend is running."""
    return {"status": "healthy"}
