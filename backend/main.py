"""PaperPulse AI FastAPI application entry point."""

from pathlib import Path
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

load_dotenv(Path(__file__).resolve().parent / ".env")

from app.api.assistant import router as assistant_router
from app.api.documents import router as documents_router

app = FastAPI(
    title="PaperPulse AI API",
    description="Backend foundation for the PaperPulse AI document summarization app.",
    version="0.1.0",
)

# Allow the local Vite development server to call this API from the browser.
frontend_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=frontend_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Keep document endpoints grouped in their API router.
app.include_router(documents_router)
app.include_router(assistant_router)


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
