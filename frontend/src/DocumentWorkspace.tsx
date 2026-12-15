import { useCallback, useEffect, useState } from 'react'
import { getDocument, listDocuments, summarizeDocument, uploadDocument, type DocumentSummary, type LibraryDocument } from './services/api'
import './DocumentWorkspace.css'

function SummaryBadge({ status }: { status: LibraryDocument['summary_status'] }) {
  return <span className={`workspace-status ${status === 'ready' ? 'status-indexed' : status === 'no_text' ? 'status-no_chunks' : 'status-not_indexed'}`}>
    {status === 'ready' ? 'Summary ready' : status === 'no_text' ? 'No readable text' : 'Needs summary'}
  </span>
}

export default function DocumentWorkspace() {
  const [documents, setDocuments] = useState<LibraryDocument[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [selected, setSelected] = useState<LibraryDocument | null>(null)
  const [summary, setSummary] = useState<DocumentSummary | null>(null)
  const [loadingLibrary, setLoadingLibrary] = useState(true)
  const [uploading, setUploading] = useState(false)
  const [summarizing, setSummarizing] = useState(false)
  const [notice, setNotice] = useState('')
  const [error, setError] = useState('')

  const refreshDocuments = useCallback(async () => {
    setLoadingLibrary(true)
    setError('')
    try {
      const result = await listDocuments()
      setDocuments(result)
      if (selectedId && !result.some((document) => document.document_id === selectedId)) {
        setSelectedId('')
        setSelected(null)
        setSummary(null)
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'The backend is unavailable. Start the PaperPulse API and retry.')
    } finally {
      setLoadingLibrary(false)
    }
  }, [selectedId])

  useEffect(() => {
    let active = true
    listDocuments()
      .then((result) => { if (active) setDocuments(result) })
      .catch((reason: unknown) => { if (active) setError(reason instanceof Error ? reason.message : 'The backend is unavailable. Start the PaperPulse API and retry.') })
      .finally(() => { if (active) setLoadingLibrary(false) })
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!selectedId) return
    let active = true
    getDocument(selectedId)
      .then((document) => {
        if (!active) return
        setSelected(document)
        setSummary(document.summary_status === 'ready' ? {
          document_id: document.document_id,
          filename: document.source_filename,
          points: document.summary_points,
          point_count: document.summary_points.length,
          mode: document.summary_mode ?? 'extractive',
          notice: document.summary_mode === 'extractive' ? 'This is a quick extractive summary. Configure the backend LLM key for a more compressed AI summary.' : null,
          status: document.summary_points.length ? 'success' : 'no_text',
        } : null)
      })
      .catch((reason: unknown) => {
        if (!active) return
        setSelectedId('')
        setSelected(null)
        setSummary(null)
        setError(reason instanceof Error ? reason.message : 'This document is no longer available. Upload it again to continue.')
      })
    return () => { active = false }
  }, [selectedId])

  const generateSummary = async (documentId: string) => {
    setError('')
    setNotice('')
    setSummarizing(true)
    try {
      const result = await summarizeDocument(documentId)
      setSummary(result)
      const document = await getDocument(documentId)
      setSelected(document)
      await refreshDocuments()
      setNotice(result.notice ?? (result.points.length ? `Created ${result.point_count} concise main points.` : 'No readable text was found in this PDF.'))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not summarize this PDF. Please retry.')
    } finally {
      setSummarizing(false)
    }
  }

  const chooseFile = async (file?: File) => {
    if (!file || uploading || summarizing) return
    setError('')
    setNotice('')
    if (!file.name.toLowerCase().endsWith('.pdf') && file.type !== 'application/pdf') {
      setError('Choose a PDF file to upload.')
      return
    }
    if (file.size > 10 * 1024 * 1024) {
      setError('This PDF is larger than the backend 10 MB upload limit.')
      return
    }

    setUploading(true)
    try {
      const uploaded = await uploadDocument(file)
      setSelectedId(uploaded.document_id)
      setSummary(null)
      setNotice(`Uploaded ${uploaded.filename}. Preparing up to 10 main points…`)
      setDocuments(await listDocuments())
      setUploading(false)
      await generateSummary(uploaded.document_id)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Upload failed. Check that the backend is running and retry.')
    } finally {
      setUploading(false)
    }
  }

  const selectDocument = (documentId: string) => {
    setSelectedId(documentId)
    setSelected(null)
    setSummary(null)
    setError('')
    setNotice('')
  }

  return <div className="workspace-shell">
    <aside className="workspace-sidebar">
      <div className="workspace-logo"><span>PP</span> PaperPulse AI</div>
      <nav aria-label="Main navigation"><button type="button" className="active">Document summaries</button></nav>
      <small className="workspace-sidebar-note">Concise research reading</small>
    </aside>

    <main className="workspace-main">
      <header className="workspace-topbar">
        <div><p>PaperPulse AI</p><span>Upload a PDF. Get the main ideas.</span></div>
        <button type="button" className="workspace-refresh" onClick={() => void refreshDocuments()} disabled={loadingLibrary}>Refresh library</button>
      </header>
      <div className="workspace-content">
        {error && <div className="workspace-alert alert-error" role="alert">{error}</div>}
        {notice && <div className="workspace-alert alert-success" role="status">{notice}</div>}

        <div className="workspace-page-heading"><div><h1>Your documents</h1><p>Each PDF is summarized into no more than 10 concise main points.</p></div><span>{documents.length} {documents.length === 1 ? 'document' : 'documents'}</span></div>
        <label className={`workspace-upload ${uploading || summarizing ? 'is-busy' : ''}`}>
          <input type="file" accept="application/pdf,.pdf" hidden disabled={uploading || summarizing} onChange={(event) => { void chooseFile(event.target.files?.[0]); event.currentTarget.value = '' }} />
          <strong>{uploading ? 'Uploading and extracting PDF…' : summarizing ? 'Writing your concise summary…' : 'Choose a PDF to summarize'}</strong>
          <span>{uploading || summarizing ? 'Please wait while PaperPulse processes the document.' : 'PDF only · Maximum 10 MB · Up to 10 main points'}</span>
        </label>

        {loadingLibrary && documents.length === 0 ? <div className="workspace-empty"><span className="workspace-spinner"/>Connecting to PaperPulse…</div>
          : documents.length === 0 ? <div className="workspace-empty"><h2>Your document list is empty</h2><p>Upload a research paper, report, or resume to see its most important points.</p></div>
            : <div className="workspace-library-grid">
              <section className="workspace-card" aria-label="Uploaded documents">
                <div className="workspace-card-heading"><h2>Uploaded PDFs</h2><span>{documents.length}</span></div>
                <div className="workspace-doc-list">{documents.map((document) => <button type="button" key={document.document_id} onClick={() => selectDocument(document.document_id)} className={`workspace-doc-row ${selectedId === document.document_id ? 'selected' : ''}`}>
                  <span className="workspace-file-icon">PDF</span><span className="workspace-doc-info"><strong>{document.source_filename}</strong><small>{document.summary_points.length} main points · {document.total_pages} {document.total_pages === 1 ? 'page' : 'pages'}</small><code>{document.document_id}</code></span><SummaryBadge status={document.summary_status}/>
                </button>)}</div>
              </section>
              <section className="workspace-card workspace-detail" aria-label="Selected document summary">
                {!selectedId ? <div className="workspace-empty"><h2>Select a PDF</h2><p>The concise summary will appear here.</p></div>
                  : selected?.document_id !== selectedId ? <div className="workspace-empty"><span className="workspace-spinner"/>Loading summary…</div>
                    : selected ? <>
                      <div className="workspace-card-heading"><div><h2>{selected.source_filename}</h2><code>{selected.document_id}</code></div><SummaryBadge status={selected.summary_status}/></div>
                      <div className="workspace-metadata"><span><b>{selected.total_pages}</b> {selected.total_pages === 1 ? 'page' : 'pages'}</span><span><b>{summary?.point_count ?? selected.summary_points.length}</b> main points</span></div>
                      {selected.summary_status === 'not_generated' && <button className="workspace-primary" type="button" onClick={() => void generateSummary(selectedId)} disabled={summarizing}>{summarizing ? 'Summarizing…' : 'Create summary'}</button>}
                      <div className="workspace-summary-list">
                        {summarizing ? <div className="workspace-empty"><span className="workspace-spinner"/>Finding the main ideas…</div>
                          : summary?.points.length ? <>
                            <h3>Key takeaways</h3>
                            {summary.notice && <p className="workspace-summary-note">{summary.notice}</p>}
                            <ol>{summary.points.slice(0, 10).map((point, index) => <li key={`${index}-${point}`}>{point}</li>)}</ol>
                          </> : <p className="workspace-muted">No readable text was found in this PDF.</p>}
                      </div>
                    </> : <p className="workspace-muted">This document is unavailable. Refresh the list or upload it again.</p>}
              </section>
            </div>}
      </div>
    </main>
  </div>
}
