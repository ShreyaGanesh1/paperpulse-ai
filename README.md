# PaperPulse AI

### Your AI-Powered Research Assistant

## Overview

PaperPulse AI is an AI-powered application designed to make reading and understanding research papers easier. Users can upload PDF documents, generate summaries, and ask questions about their documents using an AI assistant.

It uses Retrieval-Augmented Generation (RAG) to retrieve relevant information from uploaded documents and provide context-based answers with source references.

## Features

- **PDF Upload:** Upload research papers and PDF documents.
- **Text Extraction:** Extract text and page information from PDFs.
- **Document Summarization:** Generate up to 10 key points from uploaded documents.
- **AI Chat Assistant:** Ask questions and get answers based on document content.
- **Semantic Search:** Find relevant information using vector embeddings.
- **Source Citations:** View page references supporting generated answers.
- **Fallback Summarization:** Generate local extractive summaries when the AI service is unavailable.

## Tech Stack

| Category | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python, FastAPI |
| AI Integration | OpenAI API, Large Language Models |
| Document Processing | PDF Extraction, Text Chunking |
| Vector Search | Embeddings, Similarity Search |
| Storage | SQLite, In-memory storage |
| Testing | Pytest, ESLint |

## How It Works

1. Upload a PDF research paper.
2. Extract and process its text.
3. Divide the content into smaller chunks.
4. Generate embeddings for semantic search.
5. Generate a concise document summary.
6. Ask questions through the AI assistant.
7. Retrieve relevant content and generate answers with source references.

## Project Goal

To simplify academic research by helping users understand lengthy research papers, find relevant information quickly, and interact with documents through AI.

---

**PaperPulse AI — Read Less. Understand More.**
