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

export async function getDocumentChunks(documentId: string): Promise<DocumentChunk[]> {
  const response = await fetch(`${API_BASE}/api/documents/${encodeURIComponent(documentId)}/chunks`)
  if (!response.ok) throw new Error(response.status === 404 ? 'Document chunks were not found.' : 'Unable to load document chunks.')
  const payload = await response.json()
  return payload.chunks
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
