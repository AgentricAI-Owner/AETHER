import { useCallback, useEffect, useState } from 'react'
import { store } from '../core/store'
import { stateColor } from '../core/primitives'
import type { DerivedHistory, EventRecord, HistoryIndex } from '../core/types'

interface Props {
  onClose: () => void
  onFocusEntity: (id: string) => void
  onToast: (msg: string, kind?: 'info' | 'error' | 'good') => void
}

type Mode = 'replay' | 'revisions'

/**
 * HistoryPanel — Enhancements A + B (Phase 2).
 *
 * A: native lineage visualization — the persisted event log, replayed
 *    oldest-first, is the universe's lineage made visible.
 * B: time navigation — the universe can be derived at any past revision
 *    directly from the event log. Viewing history never alters history:
 *    every request is a GET and the server derives it read-only (D-7).
 */
export function HistoryPanel({ onClose, onFocusEntity, onToast }: Props) {
  const [mode, setMode] = useState<Mode>('replay')
  const [events, setEvents] = useState<EventRecord[] | null>(null)
  const [index, setIndex] = useState<HistoryIndex | null>(null)
  const [derived, setDerived] = useState<DerivedHistory | null>(null)
  const [selectedRevision, setSelectedRevision] = useState<number | null>(null)
  const [busy, setBusy] = useState(false)

  const loadReplay = useCallback(async () => {
    setBusy(true)
    const res = await store.persistence.fetchReplay()
    setEvents(res?.events ?? [])
    setBusy(false)
    if (res === null) onToast('Event replay unavailable (offline)', 'error')
  }, [onToast])

  const loadIndex = useCallback(async () => {
    setBusy(true)
    const res = await store.persistence.fetchHistoryIndex()
    setIndex(res)
    setBusy(false)
    if (res === null) onToast('History index unavailable (offline)', 'error')
  }, [onToast])

  useEffect(() => {
    if (mode === 'replay' && events === null) void loadReplay()
    if (mode === 'revisions' && index === null) void loadIndex()
  }, [mode, events, index, loadReplay, loadIndex])

  const derive = async (revision: number) => {
    setBusy(true)
    const res = await store.persistence.fetchHistoryAt(revision)
    setBusy(false)
    if (res === null) {
      onToast(`Could not derive revision ${revision}`, 'error')
      return
    }
    setDerived(res)
    setSelectedRevision(revision)
  }

  const entityName = (id: string | null | undefined) =>
    (id ? store.entity(id)?.name : undefined) ?? id ?? '—'

  return (
    <div className="overlay" onClick={onClose}>
      <div className="panel dialog history-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="panel-title">
          <span>Universe History</span>
          <span className="icon-btn" style={{ padding: '2px 7px' }} onClick={onClose}>
            ✕
          </span>
        </div>

        <div className="tabs">
          <span className={`tab ${mode === 'replay' ? 'active' : ''}`} onClick={() => setMode('replay')}>
            event replay
          </span>
          <span className={`tab ${mode === 'revisions' ? 'active' : ''}`} onClick={() => setMode('revisions')}>
            time navigation
          </span>
        </div>

        {mode === 'replay' && (
          <>
            <p className="entity-sub" style={{ margin: '6px 0 8px' }}>
              The persisted event log (P2.4) — every semantic change, first-class and replayable.{' '}
              <b>{events?.length ?? '…'}</b> events.
            </p>
            <div className="panel-scroll history-scroll">
              {(events ?? []).slice().reverse().map((e) => (
                <div
                  className="timeline-item"
                  key={e.id}
                  style={{ cursor: e.subject_type === 'entity' ? 'pointer' : 'default' }}
                  onClick={() => {
                    if (e.subject_type === 'entity' && store.entity(e.subject_id)) onFocusEntity(e.subject_id)
                  }}
                >
                  <b>
                    {e.kind} · {entityName(e.subject_id)}
                  </b>
                  <div className="timeline-time">
                    rev {e.revision} · {e.at} · {e.subject_type}
                    {e.subject_type === 'entity' && store.entity(e.subject_id) ? ' · click to focus' : ''}
                  </div>
                </div>
              ))}
              {events !== null && events.length === 0 && <div className="entity-sub">No events recorded yet.</div>}
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 8 }}>
              <button className="icon-btn" onClick={() => void loadReplay()}>
                Refresh
              </button>
            </div>
          </>
        )}

        {mode === 'revisions' && (
          <>
            <p className="entity-sub" style={{ margin: '6px 0 8px' }}>
              Derive the universe as it stood at any revision — folded read-only from the event log.
              Viewing history never alters history.
            </p>
            <div className="field">
              <label>Revision</label>
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', alignItems: 'center' }}>
                {(index?.revisions ?? []).slice().reverse().map((r) => (
                  <span
                    key={r.revision}
                    className={`chip ${selectedRevision === r.revision ? 'active' : ''}`}
                    onClick={() => void derive(r.revision)}
                    title={`${r.events} events · ${Object.keys(r.kinds).join(', ')}`}
                  >
                    rev {r.revision} ({r.events})
                  </span>
                ))}
                {(index?.revisions ?? []).length === 0 && <span className="entity-sub">No revisions recorded.</span>}
              </div>
            </div>

            {derived && (
              <div className="panel-scroll history-scroll" style={{ marginTop: 8 }}>
                <div className="timeline-item">
                  <b>
                    Revision {derived.revision} — {derived.entities.length} identities ·{' '}
                    {derived.relationships.length} relationships
                  </b>
                  <div className="timeline-time">
                    derived read-only from {derived.events_folded} events · current revision is{' '}
                    {derived.current_revision}
                  </div>
                </div>
                <div className="panel-title" style={{ marginTop: 10 }}>
                  <span>Identities at this revision</span>
                </div>
                {derived.entities.map((e) => (
                  <div
                    className="rel-row"
                    key={e.id}
                    style={{ cursor: store.entity(e.id) ? 'pointer' : 'default' }}
                    onClick={() => store.entity(e.id) && onFocusEntity(e.id)}
                    title={store.entity(e.id) ? 'Focus in current workspace' : 'This identity does not exist in the present'}
                  >
                    <span className="legend-swatch" style={{ background: stateColor(store.config, e.state) }} />
                    <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {e.name} <span style={{ color: 'var(--faint)' }}>· {e.type}</span>
                    </span>
                    <span className="rel-type">{e.state}</span>
                  </div>
                ))}
                {derived.entities.length === 0 && <div className="entity-sub">No identities at this revision.</div>}
                <div className="panel-title" style={{ marginTop: 10 }}>
                  <span>Relationships at this revision</span>
                </div>
                {derived.relationships.map((r) => (
                  <div className="rel-row" key={r.id}>
                    <span className="rel-type">{r.type}</span>
                    <span className="rel-arrow">→</span>
                    <span style={{ flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}>
                      {entityName(r.source)} → {entityName(r.target)}
                    </span>
                  </div>
                ))}
                {derived.relationships.length === 0 && (
                  <div className="entity-sub">No relationships at this revision.</div>
                )}
              </div>
            )}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6, marginTop: 8 }}>
              <button className="icon-btn" onClick={() => void loadIndex()}>
                Refresh index
              </button>
              {busy && <span className="entity-sub" style={{ alignSelf: 'center' }}>deriving…</span>}
            </div>
          </>
        )}
      </div>
    </div>
  )
}
