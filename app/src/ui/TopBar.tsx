import { PRIMITIVES } from '../core/types'
import type { ConnectionStatus } from '../core/types'
import type { RendererStats } from '../render/renderer'

interface Props {
  stats: RendererStats | null
  status: ConnectionStatus
  revision: number
  counts: { entities: number; relationships: number }
  onHelp: () => void
  onHistory: () => void
  onIngest: () => void
  onReconstruct: () => void
  onExport: () => void
  onImport: () => void
  onFit: () => void
  onToggleLeft: () => void
  onToggleRight: () => void
  leftOpen: boolean
  rightOpen: boolean
  gpuLabel: string
}

const statusMeta: Record<ConnectionStatus, { label: string; cls: string }> = {
  connecting: { label: 'connecting', cls: 'warn' },
  remote: { label: 'embedded sqlite', cls: '' },
  'local-mirror': { label: 'local mirror', cls: 'warn' },
  offline: { label: 'offline', cls: 'bad' },
}

export function TopBar(p: Props) {
  const s = statusMeta[p.status]
  return (
    <div className="topbar">
      <div className="panel brand">
        <div className="brand-mark" />
        <div>
          <div className="brand-name">AETHER</div>
          <div className="brand-sub">genesis · phase 2 · universal ingestion</div>
        </div>
      </div>

      <div className="panel primitives">
        {PRIMITIVES.map((pr) => (
          <span className="primitive-chip" key={pr} title={`${pr} primitive`}>
            {pr}
          </span>
        ))}
      </div>

      <div className="spacer" />

      <div className="panel stats" title="Render backend and frame statistics">
        <span className={`badge ${s.cls}`}>
          <span className="dot" />
          {s.label}
        </span>
        <span>
          gpu <b>{p.gpuLabel}</b>
        </span>
        <span>
          <b>{p.stats ? p.stats.fps.toFixed(0) : '—'}</b> fps
        </span>
        <span title="nodes drawn after frustum culling">
          <b>{p.stats ? p.stats.drawnNodes : '—'}</b> drawn
        </span>
        <span>
          <b>{p.counts.entities}</b> entities
        </span>
        <span>
          <b>{p.counts.relationships}</b> links
        </span>
        <span>
          rev <b>{p.revision}</b>
        </span>
      </div>

      <div className="panel" style={{ display: 'flex', gap: 6, padding: 6 }}>
        <button className={`icon-btn ${p.leftOpen ? 'active' : ''}`} onClick={p.onToggleLeft} title="Toggle universe browser">
          Browse
        </button>
        <button className="icon-btn" onClick={p.onFit} title="Fit all entities (F)">
          Fit
        </button>
        <button className={`icon-btn ${p.rightOpen ? 'active' : ''}`} onClick={p.onToggleRight} title="Toggle inspector">
          Inspect
        </button>
        <button className="icon-btn" onClick={p.onHistory} title="Universe history: event replay + time navigation (read-only)">
          History
        </button>
        <button className="icon-btn" onClick={p.onIngest} title="Universal ingestion: JSON, YAML, TOML, XML, CSV, Markdown, text, SQL — the format is not the identity">
          Ingest
        </button>
        <button className="icon-btn" onClick={p.onReconstruct} title="Run Identity Reconstruction Protocol">
          Reconstruct
        </button>
        <button className="icon-btn" onClick={p.onExport} title="Export universe bundle">
          Export
        </button>
        <button className="icon-btn" onClick={p.onImport} title="Import universe bundle">
          Import
        </button>
        <button className="icon-btn" onClick={p.onHelp} title="Command reference (?)">
          Help
        </button>
      </div>
    </div>
  )
}
