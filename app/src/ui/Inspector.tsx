import { useEffect, useMemo, useState } from 'react'
import { store } from '../core/store'
import { stateColor } from '../core/primitives'
import {
  capabilitiesOf,
  deleteEntity,
  editEntity,
  rolesOf,
} from '../core/entityEngine'
import { deleteRelationship } from '../core/relationshipEngine'
import { setEntityState } from '../core/stateEngine'
import { setRoles } from '../core/evolutionEngine'
import { identityReport, relationshipReport } from '../core/reconstruction'
import { useUniverse } from './useStore'

interface Props {
  entityId: string | null
  tab: InspectorTab
  onTab: (t: InspectorTab) => void
  onClose: () => void
  onFocus: (id: string) => void
  onToast: (msg: string, kind?: 'info' | 'error' | 'good') => void
  focusName?: number
}

export type InspectorTab = 'identity' | 'relationships' | 'state' | 'evolution' | 'lineage' | 'behavior'

export function Inspector({ entityId, tab, onTab, onClose, onFocus, onToast, focusName }: Props) {
  useUniverse()
  const entity = entityId ? store.entity(entityId) ?? null : null
  const [name, setName] = useState('')
  const [purpose, setPurpose] = useState('')
  const [type, setType] = useState('')
  const [roleDraft, setRoleDraft] = useState('')

  useEffect(() => {
    if (!entity) return
    setName(entity.name)
    setPurpose(entity.purpose ?? '')
    setType(entity.type)
    setRoleDraft('')
  }, [entity?.id, entity?.name, entity?.type, entity?.purpose])

  const rels = useMemo(() => (entity ? relationshipReport(entity) : []), [entity?.id, store.version])
  const identity = useMemo(() => (entity ? identityReport(entity) : null), [entity?.id, store.version])

  if (!entity || !identity) {
    return (
      <div className="panel side-panel right">
        <div className="panel-title">
          <span>Inspector</span>
          <span className="icon-btn" style={{ padding: '2px 7px' }} onClick={onClose}>
            ✕
          </span>
        </div>
        <div className="entity-sub" style={{ marginTop: 12 }}>
          Select an entity in the workspace to inspect its identity, relationships, state, evolution and lineage.
        </div>
      </div>
    )
  }

  const commit = () => {
    const patch: Record<string, unknown> = {}
    if (name.trim() && name !== entity.name) patch.name = name.trim()
    if (purpose !== entity.purpose) patch.purpose = purpose
    if (type !== entity.type) patch.type = type
    if (Object.keys(patch).length) {
      editEntity(entity.id, patch as any)
      onToast(`Identity updated: ${entity.name}`, 'good')
    }
  }

  return (
    <div className="panel side-panel right">
      <div className="panel-title">
        <span>Inspector</span>
        <span className="icon-btn" style={{ padding: '2px 7px' }} onClick={onClose}>
          ✕
        </span>
      </div>

      <div className="tabs">
        {(['identity', 'relationships', 'state', 'evolution', 'lineage', 'behavior'] as InspectorTab[]).map((t) => (
          <span key={t} className={`tab ${tab === t ? 'active' : ''}`} onClick={() => onTab(t)}>
            {t === 'relationships' ? 'links' : t}
          </span>
        ))}
      </div>

      <div className="panel-scroll">
        {tab === 'identity' && (
          <>
            <div className="field">
              <label>Name</label>
              <input
                id="aether-name-input"
                value={name}
                onChange={(e) => setName(e.target.value)}
                onBlur={commit}
                onKeyDown={(e) => e.key === 'Enter' && (e.target as HTMLInputElement).blur()}
              />
            </div>
            <div className="field">
              <label>Type (classification)</label>
              <select value={type} onChange={(e) => setType(e.target.value)} onBlur={commit}>
                {!store.config.default_entity_types.includes(type) && <option value={type}>{type}</option>}
                {store.config.default_entity_types.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>
            <div className="field">
              <label>Purpose</label>
              <textarea value={purpose} onChange={(e) => setPurpose(e.target.value)} onBlur={commit} />
            </div>

            <div className="field">
              <label>Roles</label>
              <div className="chip-row">
                {rolesOf(entity).map((r) => (
                  <span
                    key={r}
                    className="chip active"
                    title="Remove role (evolution, identity preserved)"
                    onClick={() => setRoles(entity.id, rolesOf(entity).filter((x) => x !== r), 'role removed')}
                  >
                    {r} ✕
                  </span>
                ))}
                <input
                  value={roleDraft}
                  placeholder="add role…"
                  onChange={(e) => setRoleDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && roleDraft.trim()) {
                      setRoles(entity.id, [...rolesOf(entity), roleDraft.trim()], 'role added')
                      setRoleDraft('')
                    }
                  }}
                  style={{
                    background: 'transparent',
                    border: '1px dashed var(--border)',
                    borderRadius: 999,
                    padding: '3px 9px',
                    outline: 'none',
                    width: 110,
                    fontSize: 11,
                  }}
                />
              </div>
            </div>

            <div className="field">
              <label>Capabilities</label>
              <div className="chip-row">
                {capabilitiesOf(entity).length === 0 && <span className="entity-sub">none declared</span>}
                {capabilitiesOf(entity).map((c) => (
                  <span key={c} className="chip">
                    {c}
                  </span>
                ))}
              </div>
            </div>

            <dl className="kv">
              <dt>Identity</dt>
              <dd className="mono">{entity.id}</dd>
              <dt>Generation</dt>
              <dd>{entity.lineage.generation}</dd>
              <dt>Origin</dt>
              <dd>{entity.lineage.origin}</dd>
              <dt>Created</dt>
              <dd className="mono">{entity.created_at}</dd>
              <dt>Degree</dt>
              <dd>{store.degree(entity.id)} relationships</dd>
            </dl>

            <div className="split">
              <button className="icon-btn grow" onClick={() => onFocus(entity.id)}>
                Focus in workspace
              </button>
              <button
                className="icon-btn grow"
                onClick={() => {
                  void navigator.clipboard?.writeText(entity.id)
                  onToast('Identity copied', 'good')
                }}
              >
                Copy ID
              </button>
            </div>
            <button
              className="icon-btn"
              style={{ width: '100%', marginTop: 8 }}
              onClick={() => {
                if (confirm(`Delete "${entity.name}"? Its identity is retained as a tombstone for reconstruction.`)) {
                  deleteEntity(entity.id)
                  onToast('Manifestation deleted · identity retained for reconstruction')
                }
              }}
            >
              Delete manifestation (identity retained)
            </button>
          </>
        )}

        {tab === 'relationships' && (
          <>
            <div className="panel-title" style={{ marginBottom: 6 }}>
              <span>{rels.length} relationships</span>
            </div>
            {rels.length === 0 && (
              <div className="entity-sub">
                Drag from this entity onto another (or use “Connect A To B”) to establish a relationship.
              </div>
            )}
            {rels.map(({ relationship, other, direction }) => (
              <div className="rel-row" key={relationship.id}>
                <span className="rel-type">{relationship.type}</span>
                <span className="rel-arrow">{direction === 'outgoing' ? '→' : '←'}</span>
                <span
                  onClick={() => other && onFocus(other.id)}
                  style={{ cursor: 'pointer', flex: 1, overflow: 'hidden', textOverflow: 'ellipsis' }}
                >
                  {other?.name ?? 'unresolved endpoint'}
                </span>
                <button className="mini-btn" onClick={() => deleteRelationship(relationship.id)}>
                  ✕
                </button>
              </div>
            ))}
            <dl className="kv" style={{ marginTop: 14 }}>
              <dt>Metadata</dt>
              <dd className="mono">{JSON.stringify(entity.metadata ?? {}, null, 0).slice(0, 160)}</dd>
            </dl>
          </>
        )}

        {tab === 'state' && (
          <>
            <div className="field">
              <label>Current state</label>
              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                <span
                  className="legend-swatch"
                  style={{ background: stateColor(store.config, entity.state), width: 14, height: 14 }}
                />
                <b style={{ fontSize: 15 }}>{entity.state}</b>
              </div>
            </div>
            <div className="field">
              <label>Transition to</label>
              <div className="chip-row">
                {store.config.states.map((s) => (
                  <span
                    key={s}
                    className={`chip ${entity.state === s ? 'active' : ''}`}
                    onClick={() => {
                      setEntityState(entity.id, s, 'manual transition')
                      onToast(`${entity.name} → ${s}`, 'good')
                    }}
                  >
                    <span
                      className="legend-swatch"
                      style={{
                        background: stateColor(store.config, s),
                        display: 'inline-block',
                        width: 7,
                        height: 7,
                        marginRight: 6,
                        verticalAlign: 'middle',
                      }}
                    />
                    {s}
                  </span>
                ))}
              </div>
            </div>
            <div className="panel-title" style={{ marginTop: 14 }}>
              <span>Transition history</span>
            </div>
            <div className="timeline" style={{ marginTop: 8 }}>
              {store.statesOf(entity.id)
                .slice()
                .reverse()
                .map((s) => (
                  <div className="timeline-item" key={s.id}>
                    <b>
                      {s.from_state ?? '∅'} → {s.to_state}
                    </b>
                    <div className="timeline-time">
                      {s.at} {s.reason ? `· ${s.reason}` : ''}
                    </div>
                  </div>
                ))}
              {store.statesOf(entity.id).length === 0 && <div className="entity-sub">No transitions recorded.</div>}
            </div>
          </>
        )}

        {tab === 'evolution' && (
          <>
            <p className="entity-sub" style={{ lineHeight: 1.6 }}>
              Evolution modifies properties, roles and capabilities while preserving identity. Generation{' '}
              <b>{entity.lineage.generation}</b>.
            </p>
            <div className="timeline" style={{ marginTop: 12 }}>
              {store
                .evolutionsOf(entity.id)
                .slice()
                .reverse()
                .map((evo) => (
                  <div className="timeline-item" key={evo.id}>
                    <b>generation {evo.generation}</b>
                    <div style={{ fontSize: 11, fontFamily: 'var(--mono)', color: '#9fb2cc' }}>
                      {JSON.stringify(evo.change).slice(0, 200)}
                    </div>
                    <div className="timeline-time">
                      {evo.at} {evo.note ? `· ${evo.note}` : ''}
                    </div>
                  </div>
                ))}
              {store.evolutionsOf(entity.id).length === 0 && <div className="entity-sub">No evolution recorded.</div>}
            </div>
          </>
        )}

        {tab === 'lineage' && (
          <>
            <dl className="kv">
              <dt>Origin</dt>
              <dd>{identity.entity.lineage.origin}</dd>
              <dt>Generation</dt>
              <dd>{identity.entity.lineage.generation}</dd>
              <dt>Class</dt>
              <dd>{identity.classifications.join(', ') || '—'}</dd>
              <dt>Roles</dt>
              <dd>{identity.roles.join(', ') || '—'}</dd>
              <dt>Ancestry</dt>
              <dd className="mono">{identity.entity.lineage.ancestry.join(', ') || '—'}</dd>
            </dl>
            <div className="panel-title">
              <span>Purpose history</span>
            </div>
            <div className="timeline" style={{ marginTop: 8 }}>
              {identity.purposes.map((p, i) => (
                <div className="timeline-item" key={i}>
                  <b>{p || '—'}</b>
                </div>
              ))}
            </div>
            <div className="panel-title" style={{ marginTop: 16 }}>
              <span>Lineage events</span>
            </div>
            <div className="timeline" style={{ marginTop: 8 }}>
              {store
                .lineageOf(entity.id)
                .slice()
                .reverse()
                .map((l) => (
                  <div className="timeline-item" key={l.id}>
                    <b>{l.phase}</b>
                    <div className="timeline-time">
                      {l.at} {l.note ? `· ${l.note}` : ''}
                    </div>
                  </div>
                ))}
              {store.lineageOf(entity.id).length === 0 && <div className="entity-sub">No lineage events.</div>}
            </div>
          </>
        )}

        {tab === 'behavior' && (
          <>
            {entity.type !== 'Agent' ? (
              <div className="entity-sub">
                Behavioral profiles apply to <b>Agent</b> identities (P2.3). This entity is a{' '}
                {entity.type || 'Node'}.
              </div>
            ) : (
              <>
                <dl className="kv">
                  <dt>Health</dt>
                  <dd>
                    <span
                      className="legend-swatch"
                      style={{
                        background: stateColor(store.config, entity.state),
                        display: 'inline-block',
                        width: 9,
                        height: 9,
                        marginRight: 6,
                      }}
                    />
                    {entity.state}
                  </dd>
                  <dt>Memory records</dt>
                  <dd>{store.memoryOf(entity.id).length}</dd>
                  <dt>Messages sent</dt>
                  <dd>{store.messagesOf(entity.id).filter((m) => m.from_agent === entity.id).length}</dd>
                  <dt>Messages received</dt>
                  <dd>{store.messagesOf(entity.id).filter((m) => m.to_agent === entity.id).length}</dd>
                  <dt>Bindings</dt>
                  <dd>{store.bindingsOf(entity.id).length}</dd>
                  <dt>Observations</dt>
                  <dd>{store.observationsBy(entity.id).length}</dd>
                </dl>

                <div className="panel-title" style={{ marginTop: 14 }}>
                  <span>Agent memory (P2.3)</span>
                </div>
                <div className="timeline" style={{ marginTop: 8 }}>
                  {store
                    .memoryOf(entity.id)
                    .slice()
                    .reverse()
                    .map((m) => (
                      <div className="timeline-item" key={m.id}>
                        <b>{m.kind}</b>
                        <div style={{ fontSize: 11, color: '#9fb2cc' }}>{m.content}</div>
                        <div className="timeline-time">{m.at}</div>
                      </div>
                    ))}
                  {store.memoryOf(entity.id).length === 0 && <div className="entity-sub">No memory recorded.</div>}
                </div>

                <div className="panel-title" style={{ marginTop: 14 }}>
                  <span>Communication (P2.6)</span>
                </div>
                <div className="timeline" style={{ marginTop: 8 }}>
                  {store
                    .messagesOf(entity.id)
                    .slice()
                    .reverse()
                    .slice(0, 20)
                    .map((m) => (
                      <div className="timeline-item" key={m.id}>
                        <b>
                          {m.from_agent === entity.id ? '→ ' : '← '}
                          {store.entity(m.from_agent === entity.id ? m.to_agent : m.from_agent)?.name ??
                            (m.from_agent === entity.id ? m.to_agent : m.from_agent)}
                        </b>
                        <div style={{ fontSize: 11, color: '#9fb2cc' }}>
                          {m.subject ? `${m.subject} · ` : ''}
                          {m.body}
                        </div>
                        <div className="timeline-time">
                          {m.created_at} {m.thread_id ? `· ${m.thread_id}` : ''}
                        </div>
                      </div>
                    ))}
                  {store.messagesOf(entity.id).length === 0 && (
                    <div className="entity-sub">No messages yet.</div>
                  )}
                </div>

                <div className="panel-title" style={{ marginTop: 14 }}>
                  <span>Bindings (P2.7)</span>
                </div>
                <div className="timeline" style={{ marginTop: 8 }}>
                  {store.bindingsOf(entity.id).map((b) => (
                    <div className="timeline-item" key={b.id}>
                      <b>
                        {b.kind} · {b.identifier}
                      </b>
                      <div className="timeline-time">
                        {b.state} · {b.id}
                      </div>
                    </div>
                  ))}
                  {store.bindingsOf(entity.id).length === 0 && (
                    <div className="entity-sub">No infrastructure bindings.</div>
                  )}
                </div>

                <div className="panel-title" style={{ marginTop: 14 }}>
                  <span>Observations recorded (P2.5)</span>
                </div>
                <div className="timeline" style={{ marginTop: 8 }}>
                  {store
                    .observationsBy(entity.id)
                    .slice()
                    .reverse()
                    .slice(0, 20)
                    .map((o) => (
                      <div className="timeline-item" key={o.id}>
                        <b>observed {store.entity(o.observed_id)?.name ?? o.observed_id}</b>
                        <div style={{ fontSize: 11, color: '#9fb2cc' }}>{o.summary}</div>
                        <div className="timeline-time">{o.at}</div>
                      </div>
                    ))}
                  {store.observationsBy(entity.id).length === 0 && (
                    <div className="entity-sub">No observations recorded.</div>
                  )}
                </div>
              </>
            )}
          </>
        )}
      </div>
    </div>
  )
}
