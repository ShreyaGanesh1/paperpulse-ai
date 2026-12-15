export type ExtractedDocument = {
  document_id: string
  filename: string
  chunk_count: number
  total_pages: number
  total_words: number
  extracted_text: string
}

export type LibraryDocument = {
  document_id: string
  source_filename: string
  chunk_count: number
  total_pages: number
  summary_status: 'ready' | 'not_generated' | 'no_text'
  summary_mode: 'llm' | 'extractive' | null
  summary_points: string[]
}

export type DocumentSummary = {
  document_id: string
  filename: string
  points: string[]
  point_count: number
  mode: 'llm' | 'extractive'
  notice: string | null
  status: 'success' | 'no_text'
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

async function responseError(response: Response, fallback: string): Promise<Error> {
  const payload = await response.json().catch(() => ({}))
  return new Error(payload.detail ?? fallback)
}

export async function uploadDocument(file: File): Promise<ExtractedDocument> {
  const body = new FormData()
  body.append('file', file)
  const response = await fetch(`${API_BASE}/api/documents/extract`, { method: 'POST', body })
  if (!response.ok) throw await responseError(response, 'Unable to process this PDF.')
  return response.json()
}

export async function listDocuments(): Promise<LibraryDocument[]> {
  const response = await fetch(`${API_BASE}/api/documents`)
  if (!response.ok) throw await responseError(response, 'Unable to load the document library.')
  const payload = await response.json()
  return payload.documents
}

export async function getDocument(documentId: string): Promise<LibraryDocument> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}`)
  if (!response.ok) {
    const error = await responseError(response, 'Unable to load this document.')
    if (response.status === 404) error.message = 'This document is no longer available. Upload the PDF again to continue.'
    throw error
  }
  return response.json()
}

export async function summarizeDocument(documentId: string): Promise<DocumentSummary> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}/summary`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ max_points: 10 }),
  })
  if (!response.ok) throw await responseError(response, 'Unable to summarize this PDF.')
  return response.json()
}
