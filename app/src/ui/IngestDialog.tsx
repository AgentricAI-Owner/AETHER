import { useRef, useState } from 'react'
import { store } from '../core/store'
import { INGEST_FORMATS } from '../core/types'
import type { IngestFormat, IngestReport } from '../core/types'

interface Props {
  onClose: () => void
  onToast: (msg: string, kind?: 'info' | 'error' | 'good') => void
  onIngested: () => void
}

const ACCEPT = '.json,.ndjson,.jsonl,.yaml,.yml,.toml,.xml,.csv,.md,.markdown,.txt,.text,.sql'

/**
 * IngestDialog — Phase 2.1 Universal Semantic Ingestion.
 *
 * Paste or open content in any supported format; AETHER determines what
 * entities, relationships, state and behaviors exist. The format is not the
 * identity: preview first (dry run), then persist through the standard
 * operation contract.
 */
export function IngestDialog({ onClose, onToast, onIngested }: Props) {
  const [content, setContent] = useState('')
  const [format, setFormat] = useState<IngestFormat>('auto')
  const [preview, setPreview] = useState<IngestReport | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const fileRef = useRef<HTMLInputElement>(null)

  const analyze = async () => {
    if (!content.trim()) {
      setError('Nothing to ingest — paste or open content first.')
      return
    }
    setBusy(true)
    setError(null)
    const hint = format === 'auto' ? undefined : format
    const report = await store.persistence.ingestPreview(content, hint)
    setBusy(false)
    if (report === null) {
      setError('Ingestion preview failed (is the engine reachable?).')
      return
    }
    if (report.ok === false || report.error) {
      setError(report.error ?? 'Ingestion failed.')
      setPreview(null)
      return
    }
    setPreview(report)
  }

  const commit = async () => {
    if (!preview) return
    setBusy(true)
    const hint = format === 'auto' ? undefined : format
    const report = await store.persistence.ingest(content, hint)
    setBusy(false)
    if (report === null || report.ok === false) {
      setError(report?.error ?? 'Ingestion failed.')
      return
    }
    const created = report.created ?? { entities: 0, relationships: 0 }
    const conflicts = report.conflicts?.length ?? 0
    onToast(
      `Ingested ${created.entities} identities · ${created.relationships} relationships` +
        (conflicts ? ` · ${conflicts} conflict(s) preserved` : ''),
      'good',
    )
    setPreview(null)
    setContent('')
    onIngested()
    onClose()
  }

  const openFile = async (file: File) => {
    const text = await file.text()
    setContent(text)
    setFormat('auto')
    setPreview(null)
    setError(null)
  }

  return (
    <div className="overlay" onClick={onClose}>
      <div className="panel dialog ingest-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="panel-title">
          <span>Universal Ingestion</span>
          <span className="icon-btn" style={{ padding: '2px 7px' }} onClick={onClose}>
            ✕
          </span>
        </div>
        <p className="entity-sub" style={{ margin: '4px 0 10px' }}>
          The format is not the identity. JSON · NDJSON · YAML · TOML · XML · CSV · Markdown ·
          plain text · SQL export — AETHER determines the entities, relationships, state and
          behaviors.
        </p>

        <div className="field">
          <label>Content</label>
          <textarea
            value={content}
            onChange={(e) => {
              setContent(e.target.value)
              setPreview(null)
            }}
            placeholder={'Paste anything — e.g.\n\nserver:\n  name: core\n  depends_on: database'}
            style={{ minHeight: 160, fontFamily: 'var(--mono)', fontSize: 12 }}
          />
        </div>

        <div className="split" style={{ alignItems: 'center', gap: 8 }}>
          <div className="field" style={{ marginBottom: 0 }}>
            <label>Format</label>
            <select value={format} onChange={(e) => setFormat(e.target.value as IngestFormat)}>
              {INGEST_FORMATS.map((f) => (
                <option key={f} value={f}>
                  {f === 'auto' ? 'auto-detect' : f}
                </option>
              ))}
            </select>
          </div>
          <button className="icon-btn" onClick={() => fileRef.current?.click()} title="Open a file">
            Open file…
          </button>
          <button className="icon-btn grow" onClick={() => void analyze()} disabled={busy}>
            Analyze
          </button>
        </div>

        {error && (
          <div className="history-banner" style={{ borderColor: 'rgba(239,68,68,0.5)', color: '#fca5a5' }}>
            {error}
          </div>
        )}

        {preview && (
          <div className="panel-scroll history-scroll" style={{ marginTop: 10 }}>
            <div className="timeline-item">
              <b>
                Detected: {preview.format} · {preview.canonical.entities} identities ·{' '}
                {preview.canonical.relationships} relationships
              </b>
              {preview.unresolved_references.length > 0 && (
                <div className="timeline-time">
                  {preview.unresolved_references.length} unresolved reference(s) — reported, never invented
                </div>
              )}
            </div>
            {preview.entities.map((e) => (
              <div className="rel-row" key={e.id}>
                <span className="rel-type">{e.type}</span>
                <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>{e.name}</span>
                <span className="rel-arrow">{e.state}</span>
              </div>
            ))}
            {preview.relationships.map((r, i) => (
              <div className="rel-row" key={i}>
                <span className="rel-type">{r.type}</span>
                <span className="rel-arrow">→</span>
                <span style={{ flex: 1 }}>
                  {preview.entities.find((e) => e.id === r.source)?.name ?? r.source} →{' '}
                  {preview.entities.find((e) => e.id === r.target)?.name ?? r.target}
                </span>
              </div>
            ))}
          </div>
        )}

        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6, marginTop: 12 }}>
          <button className="icon-btn" onClick={onClose}>
            Cancel
          </button>
          <button className="icon-btn" disabled={!preview || busy} onClick={() => void commit()}>
            Ingest into universe
          </button>
        </div>

        <input
          ref={fileRef}
          type="file"
          accept={ACCEPT}
          style={{ display: 'none' }}
          onChange={(e) => {
            const f = e.target.files?.[0]
            if (f) void openFile(f)
            e.target.value = ''
          }}
        />
      </div>
    </div>
  )
}
