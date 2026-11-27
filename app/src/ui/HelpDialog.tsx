import { COMMAND_EXAMPLES } from '../core/commandParser'
import { PRIMITIVES } from '../core/types'

interface Props {
  onClose: () => void
  onRun: (cmd: string) => void
}

const COMMANDS: Array<[string, string]> = [
  ['Create Entity Alpha', 'mint a new identity'],
  ['Create Server Node Gateway', 'classify while creating'],
  ['Connect Alpha To Beta as Depends_On', 'first-class relationship'],
  ['Alpha depends on Beta', 'natural relationship phrasing'],
  ['Set State Beta to Learning', 'state transition + history'],
  ['Rename Entity Alpha to Alpha Prime', 'identity evolves, id persists'],
  ['Inspect Entity Alpha', 'open the inspector'],
  ['Show Relationships', 'reveal the relationship graph'],
  ['Display Lineage Alpha', 'identity continuity over time'],
  ['Evolve Alpha type=Server, roles=ingress', 'evolution without replacement'],
  ['Group Alpha, Beta as Cluster', 'containment via Contains'],
  ['Search knowledge', 'semantic search over the universe'],
  ['Reconstruct', 'run the Identity Reconstruction Protocol'],
  ['Export Universe', 'portable universe bundle (JSON)'],
  ['Help', 'this reference'],
]

const SHORTCUTS: Array<[string, string]> = [
  ['scroll', 'zoom the infinite workspace'],
  ['drag', 'pan'],
  ['click / shift+click', 'select / multi-select'],
  ['drag from node', 'create a relationship'],
  ['double-click empty', 'create an entity there'],
  ['F', 'fit all entities'],
  ['0', 'reset view'],
  ['Ctrl/⌘ + K', 'focus the command bar'],
  ['Delete', 'delete selection (identity retained)'],
  ['Esc', 'clear selection / cancel link'],
  ['?', 'open this reference'],
]

export function HelpDialog({ onClose, onRun }: Props) {
  return (
    <div className="overlay" onClick={onClose}>
      <div className="panel dialog" onClick={(e) => e.stopPropagation()}>
        <h2>AETHER — Genesis Reference</h2>
        <p>
          A semantic universe built on five immutable primitives. Everything visible in the workspace is a semantic
          entity; the representation <i>is</i> the system, not a diagram of it.
        </p>

        <h3>Primitives</h3>
        <div className="chip-row">
          {PRIMITIVES.map((p) => (
            <span className="chip active" key={p}>
              {p}
            </span>
          ))}
        </div>

        <h3>Conversational commands</h3>
        <table className="cmd-table">
          <tbody>
            {COMMANDS.map(([cmd, desc]) => (
              <tr key={cmd}>
                <td style={{ width: '58%' }}>
                  <code>{cmd}</code>
                </td>
                <td style={{ color: 'var(--muted)' }}>{desc}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <div className="chip-row" style={{ marginTop: 10 }}>
          {COMMAND_EXAMPLES.slice(0, 5).map((c) => (
            <span
              key={c}
              className="chip"
              style={{ cursor: 'pointer' }}
              onClick={() => {
                onClose()
                onRun(c)
              }}
            >
              ▸ {c}
            </span>
          ))}
        </div>

        <h3>Direct manipulation</h3>
        <table className="cmd-table">
          <tbody>
            {SHORTCUTS.map(([k, desc]) => (
              <tr key={k}>
                <td style={{ width: '34%' }}>
                  <code>{k}</code>
                </td>
                <td style={{ color: 'var(--muted)' }}>{desc}</td>
              </tr>
            ))}
          </tbody>
        </table>

        <h3>Identity Reconstruction Protocol</h3>
        <p>Recovery order is fixed. Manifestations are replaceable; entities persist.</p>
        <div className="chip-row">
          {['1 identity', '2 relationships', '3 knowledge', '4 manifestation', '5 validated'].map((p) => (
            <span className="chip" key={p}>
              {p}
            </span>
          ))}
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 20 }}>
          <button className="icon-btn" onClick={onClose}>
            Close
          </button>
        </div>
      </div>
    </div>
  )
}
