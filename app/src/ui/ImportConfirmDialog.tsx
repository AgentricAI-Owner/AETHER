interface Props {
  incomingEntities: number
  incomingRelationships: number
  currentEntities: number
  currentRelationships: number
  onConfirm: () => void
  onCancel: () => void
}

/**
 * Importing a universe bundle *replaces* the working universe, so the user
 * must see the cost before it happens. Identity tombstones survive the
 * replacement server-side, but everything currently on screen does not.
 */
export function ImportConfirmDialog({
  incomingEntities,
  incomingRelationships,
  currentEntities,
  currentRelationships,
  onConfirm,
  onCancel,
}: Props) {
  return (
    <div className="overlay" onClick={onCancel}>
      <div className="panel dialog" onClick={(e) => e.stopPropagation()}>
        <h2>Replace universe?</h2>
        <p>
          Importing replaces the current universe with the contents of the bundle. Deleted identities remain
          recoverable through the Identity Reconstruction Protocol, but the entities below are cleared from the
          workspace.
        </p>
        <table className="cmd-table">
          <tbody>
            <tr>
              <td>Current universe</td>
              <td style={{ color: 'var(--muted)' }}>
                {currentEntities} entities · {currentRelationships} relationships
              </td>
            </tr>
            <tr>
              <td>Imported bundle</td>
              <td style={{ color: 'var(--muted)' }}>
                {incomingEntities} entities · {incomingRelationships} relationships
              </td>
            </tr>
          </tbody>
        </table>
        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 20 }}>
          <button className="icon-btn" onClick={onCancel}>
            Cancel
          </button>
          <button className="icon-btn primary" onClick={onConfirm}>
            Replace universe
          </button>
        </div>
      </div>
    </div>
  )
}
