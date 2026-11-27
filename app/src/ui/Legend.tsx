import { store } from '../core/store'
import { stateColor } from '../core/primitives'

interface Props {
  stateFilter: string | null
  onFilter: (state: string | null) => void
}

export function Legend({ stateFilter, onFilter }: Props) {
  const counts = new Map<string, number>()
  for (const e of store.entities.values()) counts.set(e.state, (counts.get(e.state) ?? 0) + 1)

  return (
    <div className="panel legend">
      <div className="panel-title">
        <span>State indicators</span>
        <span className="icon-btn" style={{ padding: '1px 6px' }} onClick={() => onFilter(null)}>
          all
        </span>
      </div>
      {store.config.states.slice(0, 9).map((s) => (
        <div
          key={s}
          className={`legend-row ${stateFilter === s ? 'active' : ''}`}
          onClick={() => onFilter(stateFilter === s ? null : s)}
          title={`Filter workspace to ${s}`}
        >
          <span className="legend-swatch" style={{ background: stateColor(store.config, s) }} />
          <span style={{ flex: 1 }}>{s}</span>
          <span style={{ color: 'var(--faint)', fontFamily: 'var(--mono)', fontSize: 10 }}>
            {counts.get(s) ?? 0}
          </span>
        </div>
      ))}
    </div>
  )
}
