import { useCallback, useEffect, useState } from 'react'
import {
  askAssistant,
  getDocument,
  getDocumentChunks,
  indexDocument,
  listDocuments,
  uploadDocument,
  type AssistantSource,
  type DocumentChunk,
  type LibraryDocument,
} from './services/api'
import './DocumentWorkspace.css'

type View = 'library' | 'assistant'
type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  text: string
  sources?: AssistantSource[]
  unsupported?: boolean
}

function StatusBadge({ status }: { status: LibraryDocument['index_status'] }) {
  const label = status === 'indexed' ? 'Indexed' : status === 'no_chunks' ? 'No text found' : 'Needs indexing'
  return <span className={`workspace-status status-${status}`}>{label}</span>
}

function SourceCards({ sources }: { sources: AssistantSource[] }) {
  if (!sources.length) return <p className="workspace-muted">No source passages were returned for this answer.</p>
  return <div className="workspace-sources">
    <strong>Sources used</strong>
    {sources.map((source) => <details className="workspace-source" key={`${source.document_id}-${source.chunk_id}`}>
      <summary><span>{source.citation}</span> {source.filename ?? 'Document'}
        {source.page_number != null && <small> · Page {source.page_number}</small>}
      </summary>
      <p className="source-meta">{[source.section_title, source.chunk_id, source.relevance_score != null ? `Relevance ${Math.round(source.relevance_score * 100)}%` : null].filter(Boolean).join(' · ')}</p>
      <p>{source.text}</p>
    </details>)}
  </div>
}

export default function DocumentWorkspace() {
  const [view, setView] = useState<View>('library')
  const [documents, setDocuments] = useState<LibraryDocument[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [selected, setSelected] = useState<LibraryDocument | null>(null)
  const [chunks, setChunks] = useState<DocumentChunk[]>([])
  const [loadingLibrary, setLoadingLibrary] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [workflowMessage, setWorkflowMessage] = useState('')
  const [workflowError, setWorkflowError] = useState('')
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [asking, setAsking] = useState(false)

  const refreshDocuments = useCallback(async (showLoading = true) => {
    if (showLoading) setLoadingLibrary(true)
    setWorkflowError('')
    try {
      const nextDocuments = await listDocuments()
      setDocuments(nextDocuments)
      if (selectedId && !nextDocuments.some((document) => document.document_id === selectedId)) {
        setSelectedId('')
        setSelected(null)
        setChunks([])
      }
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : 'The backend is unavailable. Start the PaperPulse API and try again.')
    } finally {
      setLoadingLibrary(false)
    }
  }, [selectedId])

  useEffect(() => {
    let active = true
    listDocuments()
      .then((nextDocuments) => { if (active) setDocuments(nextDocuments) })
      .catch((error: unknown) => { if (active) setWorkflowError(error instanceof Error ? error.message : 'The backend is unavailable. Start the PaperPulse API and try again.') })
      .finally(() => { if (active) setLoadingLibrary(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!selectedId) return
    let active = true
    Promise.all([getDocument(selectedId), getDocumentChunks(selectedId)])
      .then(([document, documentChunks]) => {
        if (!active) return
        setSelected(document)
        setChunks(documentChunks)
      })
      .catch((error: unknown) => {
        if (!active) return
        setSelectedId('')
        setSelected(null)
        setChunks([])
        setWorkflowError(error instanceof Error ? error.message : 'Unable to retrieve this document.')
      })
    return () => { active = false }
  }, [selectedId])

  const chooseFile = async (file?: File) => {
    if (!file) return
    setWorkflowMessage('')
    setWorkflowError('')
    if (!file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') {
      setWorkflowError('Choose a PDF file to upload.')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      setWorkflowError('This PDF is larger than the backend 10 MB upload limit.')
      return
    }

    setUploading(true)
    try {
      const uploaded = await uploadDocument(file)
      setSelectedId(uploaded.document_id)
      setMessages([])
      setWorkflowMessage(`Uploaded ${uploaded.filename} and created ${uploaded.chunk_count} text chunks.`)
      const updated = await listDocuments()
      setDocuments(updated)
      setUploading(false)
      if (uploaded.chunk_count > 0) {
        setIndexing(true)
        try {
          const indexed = await indexDocument(uploaded.document_id)
          setWorkflowMessage(`PDF processed and ${indexed.indexed_count} chunks indexed. You can ask questions now.`)
          const refreshed = await listDocuments()
          setDocuments(refreshed)
          setSelected(await getDocument(uploaded.document_id))
        } catch (error) {
          setWorkflowError(`The PDF was uploaded, but indexing failed. Select it and retry indexing. ${error instanceof Error ? error.message : ''}`)
        } finally {
          setIndexing(false)
        }
      } else {
        setWorkflowMessage('The PDF was uploaded, but no readable text was found to index.')
      }
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : 'Upload failed. Check that the backend is running and retry.')
    } finally {
      setUploading(false)
    }
  }

  const retryIndex = async () => {
    if (!selectedId || indexing) return
    setWorkflowError('')
    setWorkflowMessage('')
    setIndexing(true)
    try {
      const result = await indexDocument(selectedId)
      setWorkflowMessage(result.status === 'no_chunks' ? 'This document contains no text chunks to index.' : `Indexed ${result.indexed_count} chunks.`)
      await refreshDocuments()
      const detail = await getDocument(selectedId)
      setSelected(detail)
    } catch (error) {
      setWorkflowError(error instanceof Error ? error.message : 'Indexing failed. Please retry.')
    } finally {
      setIndexing(false)
    }
  }

  const sendQuestion = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    const prompt = question.trim()
    if (!prompt || asking) return
    const userMessage: ChatMessage = { id: crypto.randomUUID(), role: 'user', text: prompt }
    const answerId = crypto.randomUUID()
    setMessages((current) => [...current, userMessage, { id: answerId, role: 'assistant', text: 'Searching indexed documents…' }])
    setQuestion('')
    setAsking(true)
    try {
      const result = await askAssistant(prompt, 5, selectedId || undefined)
      setMessages((current) => current.map((message) => message.id === answerId
        ? { ...message, text: result.answer, sources: result.sources, unsupported: result.status === 'insufficient_information' }
        : message))
    } catch (error) {
      const message = error instanceof Error ? error.message : 'The assistant could not answer. Please try again.'
      setMessages((current) => current.map((item) => item.id === answerId ? { ...item, text: message, unsupported: true } : item))
    } finally {
      setAsking(false)
    }
  }

  return <div className="workspace-shell">
    <aside className="workspace-sidebar">
      <button className="workspace-logo" type="button" onClick={() => setView('library')}><span>PP</span> PaperPulse AI</button>
      <nav aria-label="Main navigation">
        <button type="button" className={view === 'library' ? 'active' : ''} onClick={() => setView('library')}>Document library</button>
        <button type="button" className={view === 'assistant' ? 'active' : ''} onClick={() => setView('assistant')}>AI assistant</button>
      </nav>
      <small className="workspace-sidebar-note">PDF research workspace</small>
    </aside>

    <main className="workspace-main">
      <header className="workspace-topbar">
        <div><p>PaperPulse AI</p><span>Understand more. Read less.</span></div>
        <button type="button" className="workspace-refresh" onClick={() => void refreshDocuments()} disabled={loadingLibrary}>Refresh library</button>
      </header>

      <div className="workspace-content">
        {workflowError && <div className="workspace-alert alert-error" role="alert">{workflowError}</div>}
        {workflowMessage && <div className="workspace-alert alert-success" role="status">{workflowMessage}</div>}

        {view === 'library' ? <>
          <div className="workspace-page-heading"><div><h1>Document library</h1><p>Upload a PDF to extract, chunk, and index its contents.</p></div><span>{documents.length} {documents.length === 1 ? 'document' : 'documents'}</span></div>
          <label className={`workspace-upload ${uploading || indexing ? 'is-busy' : ''}`}>
            <input type="file" accept="application/pdf,.pdf" hidden disabled={uploading || indexing} onChange={(event) => { void chooseFile(event.target.files?.[0]); event.currentTarget.value = '' }} />
            <strong>{uploading ? 'Uploading and processing PDF…' : indexing ? 'Generating embeddings and indexing…' : 'Choose a PDF to upload'}</strong>
            <span>{uploading || indexing ? 'This can take a little while for a first model download.' : 'PDF only · Maximum 10 MB · Processing starts automatically'}</span>
          </label>

          {loadingLibrary && documents.length === 0 ? <div className="workspace-empty"><span className="workspace-spinner"/>Connecting to the document library…</div>
            : documents.length === 0 ? <div className="workspace-empty"><h2>Your library is empty</h2><p>Upload a research paper or report to begin.</p></div>
              : <div className="workspace-library-grid">
                <section className="workspace-card" aria-label="Uploaded documents">
                  <div className="workspace-card-heading"><h2>Uploaded PDFs</h2><span>{documents.length}</span></div>
                  <div className="workspace-doc-list">{documents.map((document) => <button type="button" key={document.document_id} onClick={() => { setSelectedId(document.document_id); setMessages([]); setWorkflowError(''); setWorkflowMessage('') }} className={`workspace-doc-row ${selectedId === document.document_id ? 'selected' : ''}`}>
                    <span className="workspace-file-icon">PDF</span><span className="workspace-doc-info"><strong>{document.source_filename}</strong><small>{document.chunk_count} chunks · {document.total_pages} pages</small><code>{document.document_id}</code></span><StatusBadge status={document.index_status}/>
                  </button>)}</div>
                </section>
                <section className="workspace-card workspace-detail" aria-label="Selected document details">
                  {!selectedId ? <div className="workspace-empty"><h2>Select a document</h2><p>Its metadata and extracted chunks will appear here.</p></div>
                    : selected?.document_id !== selectedId ? <div className="workspace-empty"><span className="workspace-spinner"/>Loading document details…</div>
                      : selected ? <>
                        <div className="workspace-card-heading"><div><h2>{selected.source_filename}</h2><code>{selected.document_id}</code></div><StatusBadge status={selected.index_status}/></div>
                        <div className="workspace-metadata"><span><b>{selected.total_pages}</b> pages</span><span><b>{selected.chunk_count}</b> chunks</span><span><b>{selected.indexed_count}</b> indexed</span></div>
                        {selected.chunk_count > 0 && selected.index_status !== 'indexed' && <button className="workspace-primary" type="button" onClick={() => void retryIndex()} disabled={indexing}>{indexing ? 'Indexing…' : 'Index this document'}</button>}
                        <h3 className="workspace-subheading">Extracted chunks</h3>
                        <div className="workspace-chunks">{chunks.length ? chunks.map((chunk) => <article key={chunk.chunk_id} className="workspace-chunk"><div><strong>Chunk {chunk.chunk_index}</strong><small>{chunk.page_number != null ? `Page ${chunk.page_number}` : 'Page unavailable'}{chunk.section_title ? ` · ${chunk.section_title}` : ''}</small></div><p>{chunk.text}</p><code>{chunk.chunk_id}</code></article>) : <p className="workspace-muted">No readable text was extracted from this document.</p>}</div>
                      </> : <p className="workspace-muted">Document details are unavailable.</p>}
                </section>
              </div>}
        </> : <>
          <div className="workspace-page-heading"><div><h1>Ask your documents</h1><p>Answers are grounded in indexed PDF passages and include their sources.</p></div></div>
          <section className="workspace-chat-card">
            <label className="workspace-document-filter" htmlFor="chat-document">Search scope
              <select id="chat-document" value={selectedId} disabled={asking} onChange={(event) => { setSelectedId(event.target.value); setMessages([]) }}>
                <option value="">All indexed documents</option>
                {documents.map((document) => <option key={document.document_id} value={document.document_id}>{document.source_filename} — {document.index_status === 'indexed' ? 'indexed' : 'not indexed'}</option>)}
              </select>
            </label>
            <div className="workspace-chat-history" aria-live="polite">
              {messages.length === 0 ? <div className="workspace-chat-empty"><span>✦</span><h2>What would you like to know?</h2><p>Ask about a paper’s methods, findings, or conclusions. Select a document above or search all indexed documents.</p></div>
                : messages.map((message) => <article key={message.id} className={`workspace-message message-${message.role}`}>
                  <div className="workspace-message-label">{message.role === 'user' ? 'You' : 'PaperPulse AI'}{asking && message.role === 'assistant' && message.id === messages[messages.length - 1].id && <span className="workspace-spinner"/>}</div>
                  <p className={message.unsupported ? 'message-notice' : ''}>{message.text}</p>
                  {message.role === 'assistant' && message.sources && <SourceCards sources={message.sources} />}
                </article>)}
            </div>
            <form className="workspace-chat-form" onSubmit={(event) => void sendQuestion(event)}>
              <textarea value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask a question about your PDFs…" rows={2} maxLength={2000} disabled={asking} aria-label="Your question" />
              <button className="workspace-primary" type="submit" disabled={!question.trim() || asking}>{asking ? 'Thinking…' : 'Send question'}</button>
            </form>
            {documents.length === 0 && <p className="workspace-chat-hint">Upload a PDF in the library to get started. The assistant searches indexed documents only.</p>}
          </section>
        </>}
      </div>
    </main>
  </div>
}
