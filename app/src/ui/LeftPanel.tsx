import { useMemo, useState } from 'react'
import { store } from '../core/store'
import { stateColor } from '../core/primitives'
import { localSearch } from '../core/search'
import type { Entity } from '../core/types'
import { useUniverse } from './useStore'

interface Props {
  selection: Set<string>
  relFilter: string | null
  onRelFilter: (type: string | null) => void
  onSelect: (id: string, additive?: boolean) => void
  onToast: (msg: string, kind?: 'info' | 'error' | 'good') => void
}

export function LeftPanel({ selection, relFilter, onRelFilter, onSelect, onToast }: Props) {
  useUniverse()
  const [query, setQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState<string | null>(null)

  const results = useMemo(() => (query.trim() ? localSearch(query, 80) : []), [query])

  const entities = useMemo(() => {
    const all = [...store.entities.values()]
    const filtered = typeFilter ? all.filter((e) => e.type === typeFilter) : all
    if (!query.trim()) return filtered.sort((a, b) => a.name.localeCompare(b.name))
    const ids = new Set(results.filter((r) => r.kind === 'entity').map((r) => r.id))
    return filtered.filter((e) => ids.has(e.id)).sort((a, b) => a.name.localeCompare(b.name))
  }, [query, results, typeFilter, store.version])

  const types = useMemo(() => {
    const m = new Map<string, number>()
    for (const e of store.entities.values()) m.set(e.type, (m.get(e.type) ?? 0) + 1)
    return [...m.entries()].sort((a, b) => b[1] - a[1])
  }, [store.version])

  const relTypes = useMemo(() => {
    const m = new Map<string, number>()
    for (const r of store.relationships.values()) m.set(r.type, (m.get(r.type) ?? 0) + 1)
    return [...m.entries()].sort((a, b) => b[1] - a[1])
  }, [store.version])

  return (
    <div className="panel side-panel left">
      <div className="panel-title">
        <span>Universe browser</span>
        <span>{store.entities.size}</span>
      </div>

      <input
        className="field-input"
        placeholder="Search identity, type, purpose…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        style={{
          background: 'rgba(255,255,255,0.035)',
          border: '1px solid var(--border)',
          borderRadius: 8,
          padding: '7px 9px',
          outline: 'none',
          width: '100%',
        }}
      />

      <div className="chip-row">
        <span className={`chip ${typeFilter === null ? 'active' : ''}`} onClick={() => setTypeFilter(null)}>
          all
        </span>
        {types.slice(0, 10).map(([t, n]) => (
          <span
            key={t}
            className={`chip ${typeFilter === t ? 'active' : ''}`}
            onClick={() => setTypeFilter(typeFilter === t ? null : t)}
            title={`${n} entities`}
          >
            {t} · {n}
          </span>
        ))}
      </div>

      <div className="panel-title">
        <span>Entities</span>
        <span>{entities.length}</span>
      </div>

      <div className="panel-scroll">
        {entities.length === 0 && <div className="entity-sub">No entities yet. Type “Create Entity Alpha”.</div>}
        {entities.slice(0, 400).map((e) => (
          <div
            key={e.id}
            className={`entity-row ${selection.has(e.id) ? 'selected' : ''}`}
            onClick={(ev) => onSelect(e.id, ev.shiftKey || ev.metaKey || ev.ctrlKey)}
            title={e.purpose || e.id}
          >
            <span
              className="entity-dot"
              style={{
                background: e.representation.color ?? stateColor(store.config, e.state),
                color: e.representation.color ?? stateColor(store.config, e.state),
              }}
            />
            <span className="entity-meta">
              <div className="entity-name">{e.name}</div>
              <div className="entity-sub">
                {e.type} · {e.state} · deg {store.degree(e.id)}
              </div>
            </span>
          </div>
        ))}
      </div>

      <div className="panel-title">
        <span>Relationship types</span>
        <span>{store.relationships.size}</span>
      </div>
      <div className="chip-row" style={{ maxHeight: 96, overflowY: 'auto' }}>
        {relTypes.length === 0 && <span className="entity-sub">No relationships yet.</span>}
        {relTypes.map(([t, n]) => (
          <span
            key={t}
            className={`chip ${relFilter === t ? 'active' : ''}`}
            onClick={() => {
              const next = relFilter === t ? null : t
              onRelFilter(next)
              onToast(next ? `Filtering relationships to ${next}` : 'Relationship filter cleared')
            }}
            title={`${n} relationships`}
          >
            {t} · {n}
          </span>
        ))}
      </div>
    </div>
  )
}

export function entityLine(e: Entity): string {
  return `${e.type} · ${e.state}`
}
