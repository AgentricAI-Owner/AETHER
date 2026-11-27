import { store } from '../core/store'
import { stateColor } from '../core/primitives'

interface Props {
  x: number
  y: number
  entityId: string | null
  onInspect: (id: string) => void
  onFocus: (id: string) => void
  onSetState: (id: string, state: string) => void
  onStartLink: (id: string) => void
  onDelete: (id: string) => void
  onCreateAt: (x: number, y: number) => void
  onFit: () => void
  onClose: () => void
}

export function ContextMenu(p: Props) {
  const entity = p.entityId ? store.entity(p.entityId) : null
  const left = Math.min(p.x, window.innerWidth - 240)
  const top = Math.min(p.y, window.innerHeight - 320)

  return (
    <div className="panel context-menu" style={{ left, top }} onClick={(e) => e.stopPropagation()}>
      {entity ? (
        <>
          <div className="context-item" onClick={() => (p.onInspect(entity.id), p.onClose())}>
            Inspect entity <span className="key">I</span>
          </div>
          <div className="context-item" onClick={() => (p.onFocus(entity.id), p.onClose())}>
            Focus in workspace <span className="key">F</span>
          </div>
          <div className="context-item" onClick={() => (p.onStartLink(entity.id), p.onClose())}>
            Connect to… <span className="key">drag</span>
          </div>
          <div className="context-sep" />
          <div className="panel-title" style={{ padding: '2px 10px 6px' }}>
            Set state
          </div>
          <div className="chip-row" style={{ padding: '0 8px 8px' }}>
            {store.config.states.map((s) => (
              <span
                key={s}
                className={`chip ${entity.state === s ? 'active' : ''}`}
                onClick={() => {
                  p.onSetState(entity.id, s)
                  p.onClose()
                }}
                title={s}
              >
                <span
                  className="legend-swatch"
                  style={{
                    background: stateColor(store.config, s),
                    display: 'inline-block',
                    width: 7,
                    height: 7,
                    marginRight: 5,
                    verticalAlign: 'middle',
                  }}
                />
                {s}
              </span>
            ))}
          </div>
          <div className="context-sep" />
          <div
            className="context-item"
            style={{ color: '#fca5a5' }}
            onClick={() => (p.onDelete(entity.id), p.onClose())}
          >
            Delete manifestation <span className="key">del</span>
          </div>
        </>
      ) : (
        <>
          <div className="context-item" onClick={() => (p.onCreateAt(p.x, p.y), p.onClose())}>
            Create entity here
          </div>
          <div className="context-item" onClick={() => (p.onFit(), p.onClose())}>
            Fit all entities <span className="key">F</span>
          </div>
        </>
      )}
    </div>
  )
}
