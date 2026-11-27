import { store } from '../core/store'
import { stateColor } from '../core/primitives'

interface Props {
  stateFilter: string | null
  onFilter: (state: string | null) => void
}

/**
 * Legend — state indicators and (Phase 2, Enhancement D) health states.
 *
 * Health states are behavioral: they ride the state primitive but carry
 * behavioral meaning (Healthy, Degraded, Warning, Failed, Recovering,
 * Reconstructed) and can drive automation and agent activation.
 */
export function Legend({ stateFilter, onFilter }: Props) {
  const counts = new Map<string, number>()
  for (const e of store.entities.values()) counts.set(e.state, (counts.get(e.state) ?? 0) + 1)

  const healthStates = store.config.health_states ?? []
  const healthSet = new Set(healthStates)
  const baseStates = store.config.states.filter((s) => !healthSet.has(s))

  return (
    <div className="panel legend">
      <div className="panel-title">
        <span>State indicators</span>
        <span className="icon-btn" style={{ padding: '1px 6px' }} onClick={() => onFilter(null)}>
          all
        </span>
      </div>
      {baseStates.slice(0, 9).map((s) => (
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
      {healthStates.length > 0 && (
        <>
          <div className="panel-title" style={{ marginTop: 10 }}>
            <span>Health states</span>
          </div>
          {healthStates.map((s) => (
            <div
              key={s}
              className={`legend-row ${stateFilter === s ? 'active' : ''}`}
              onClick={() => onFilter(stateFilter === s ? null : s)}
              title={`Filter workspace to health state ${s}`}
            >
              <span className="legend-swatch" style={{ background: stateColor(store.config, s) }} />
              <span style={{ flex: 1 }}>{s}</span>
              <span style={{ color: 'var(--faint)', fontFamily: 'var(--mono)', fontSize: 10 }}>
                {counts.get(s) ?? 0}
              </span>
            </div>
          ))}
        </>
      )}
    </div>
  )
}
