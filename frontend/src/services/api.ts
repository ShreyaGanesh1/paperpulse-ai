export type SummaryLength = 'Short' | 'Medium' | 'Detailed'

export type DocumentChunk = {
  chunk_id: string
  document_id: string
  chunk_index: number
  text: string
  section_title: string | null
  page_number: number | null
  character_count: number
  source_filename: string
}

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
  index_status: 'indexed' | 'not_indexed' | 'no_chunks'
  indexed_count: number
}

export type SearchResult = DocumentChunk & { score: number }

export type SearchResponse = {
  query: string
  top_k: number
  document_id: string | null
  result_count: number
  results: SearchResult[]
}

export type IndexStatus = {
  document_id: string
  indexed_count: number
  status: 'indexed' | 'not_indexed' | 'no_chunks'
}

export type AssistantSource = {
  citation: string
  document_id: string | null
  filename: string | null
  chunk_id: string | null
  chunk_index: number | null
  section_title: string | null
  page_number: number | null
  relevance_score: number | null
  text: string
}

export type AssistantResponse = {
  answer: string
  sources: AssistantSource[]
  retrieved_count: number
  status: 'answered' | 'insufficient_information'
}

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000'

export async function uploadDocument(file: File): Promise<ExtractedDocument> {
  const body = new FormData()
  body.append('file', file)
  const response = await fetch(`${API_BASE}/api/documents/extract`, { method: 'POST', body })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new Error(payload.detail ?? 'Unable to process this PDF.')
  }
  return response.json()
}

export async function listDocuments(): Promise<LibraryDocument[]> {
  const response = await fetch(`${API_BASE}/api/documents`)
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? 'Unable to load the document library.')
  const payload = await response.json()
  return payload.documents
}

export async function getDocument(documentId: string): Promise<LibraryDocument> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}`)
  if (!response.ok) throw new Error(response.status === 404 ? 'This document is no longer available. Upload it again to continue.' : 'Unable to load this document.')
  return response.json()
}

export async function getDocumentChunks(documentId: string): Promise<DocumentChunk[]> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}/chunks`)
  if (!response.ok) throw new Error(response.status === 404 ? 'Document chunks were not found.' : 'Unable to load document chunks.')
  const payload = await response.json()
  return payload.chunks
}

export async function indexDocument(documentId: string): Promise<IndexStatus> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}/index`, { method: 'POST' })
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? 'Unable to index this document.')
  return response.json()
}

export async function getIndexStatus(documentId: string): Promise<IndexStatus> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}/index`)
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? 'Unable to read indexing status.')
  return response.json()
}

export async function searchDocuments(query: string, topK = 5, documentId?: string): Promise<SearchResponse> {
  const response = await fetch(`${API_BASE}/api/documents/search`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ query, top_k: topK, ...(documentId ? { document_id: documentId } : {}) }),
  })
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? 'Semantic search failed.')
  return response.json()
}

export async function askAssistant(question: string, topK = 5, documentId?: string): Promise<AssistantResponse> {
  const response = await fetch(`${API_BASE}/api/assistant/ask`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ question, top_k: topK, ...(documentId ? { document_id: documentId } : {}) }),
  })
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).detail ?? 'The assistant could not answer this question.')
  return response.json()
}

export type SummaryRequest = {
  file: File
  length: SummaryLength
}

/** Future FastAPI boundary. The frontend deliberately reports unavailable backend work. */
export async function requestSummary({ file, length }: SummaryRequest): Promise<never> {
  void file
  void length
  throw new Error('Summarization requires the PaperPulse FastAPI backend.')
}
