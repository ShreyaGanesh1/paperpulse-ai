import { useState } from 'react'
import { askAssistant, indexDocument, type AssistantResponse } from './services/api'
import './RagAssistant.css'

export default function RagAssistant() {
  const [open, setOpen] = useState(false)
  const [question, setQuestion] = useState('')
  const [documentId, setDocumentId] = useState('')
  const [answer, setAnswer] = useState<AssistantResponse | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [indexing, setIndexing] = useState(false)
  const [indexMessage, setIndexMessage] = useState('')

  const submit = async (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    if (!question.trim() || loading) return
    setLoading(true)
    setError('')
    setAnswer(null)
    try {
      setAnswer(await askAssistant(question.trim(), 5, documentId.trim() || undefined))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The assistant could not answer this question.')
    } finally {
      setLoading(false)
    }
  }

  const indexSelected = async () => {
    if (!documentId.trim() || indexing) return
    setIndexing(true)
    setIndexMessage('')
    setError('')
    try {
      const result = await indexDocument(documentId.trim())
      setIndexMessage(result.status === 'no_chunks' ? 'This document has no text chunks to index.' : `Indexed ${result.indexed_count} chunks. You can ask a question now.`)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not index this document.')
    } finally {
      setIndexing(false)
    }
  }

  return <>
    <button className="assistant-launcher" type="button" onClick={() => setOpen(!open)} aria-expanded={open}>
      {open ? 'Close assistant' : 'Ask your documents'}
    </button>
    {open && <section className="assistant-panel" aria-label="PaperPulse document assistant">
      <header className="assistant-header">
        <div><strong>Document assistant</strong><small>Answers grounded in your indexed PDFs</small></div>
        <button type="button" onClick={() => setOpen(false)} aria-label="Close assistant">×</button>
      </header>
      <form className="assistant-form" onSubmit={submit}>
        <label htmlFor="assistant-document">Document ID <span>(optional, blank searches all indexed documents)</span></label>
        <input id="assistant-document" value={documentId} onChange={(event) => setDocumentId(event.target.value)} placeholder="Paste a document ID to limit the answer" />
        {documentId.trim() && <button className="assistant-index" type="button" onClick={indexSelected} disabled={indexing}>{indexing ? 'Indexing document…' : 'Index this document'}</button>}
        <label htmlFor="assistant-question">Your question</label>
        <textarea id="assistant-question" value={question} onChange={(event) => setQuestion(event.target.value)} placeholder="Ask about findings, methods, or conclusions…" rows={3} maxLength={2000} />
        <button className="assistant-submit" type="submit" disabled={!question.trim() || loading}>{loading ? 'Searching documents…' : 'Ask assistant'}</button>
      </form>
      <div className="assistant-result" aria-live="polite">
        {loading && <p className="assistant-muted">Finding relevant passages and preparing an answer…</p>}
        {error && <p className="assistant-error">{error}</p>}
        {indexMessage && <p className="assistant-muted">{indexMessage}</p>}
        {answer && <>
          <p className="assistant-answer">{answer.answer}</p>
          {answer.sources.length > 0 && <div className="assistant-sources">
            <strong>Sources</strong>
            {answer.sources.map((source) => <article key={`${source.document_id}-${source.chunk_id}`}>
              <b>{source.citation} · {source.filename ?? 'Document'}</b>
              <small>{[source.page_number != null ? `Page ${source.page_number}` : null, source.section_title, source.chunk_id].filter(Boolean).join(' · ')}</small>
              <p>{source.text}</p>
            </article>)}
          </div>}
        </>}
      </div>
    </section>}
  </>
}
