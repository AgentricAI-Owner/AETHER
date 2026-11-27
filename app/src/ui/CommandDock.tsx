import { useEffect, useMemo, useRef, useState } from 'react'
import { COMMAND_EXAMPLES } from '../core/commandParser'
import { localSearch } from '../core/search'
import { stateColor } from '../core/primitives'
import { store } from '../core/store'

interface Props {
  onSubmit: (text: string) => void
  onPick: (id: string) => void
  focusToken: number
}

export function CommandDock({ onSubmit, onPick, focusToken }: Props) {
  const [value, setValue] = useState('')
  const [open, setOpen] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  useEffect(() => {
    inputRef.current?.focus()
  }, [focusToken])

  const results = useMemo(() => (value.trim() ? localSearch(value, 8) : []), [value])

  const submit = () => {
    const text = value.trim()
    if (!text) return
    onSubmit(text)
    setValue('')
    setOpen(false)
  }

  return (
    <div className="command-dock">
      {open && results.length > 0 && (
        <div className="panel search-results">
          {results.map((r, i) => (
            <div
              key={r.kind + r.id}
              className={`result-row ${i === 0 ? 'active' : ''}`}
              onMouseDown={(e) => {
                e.preventDefault()
                onPick(r.id)
                setValue('')
                setOpen(false)
              }}
            >
              <span className="result-kind">{r.kind}</span>
              <span style={{ flex: 1 }}>{r.name}</span>
              <span className="entity-sub">{r.snippet}</span>
              {r.kind === 'entity' && (
                <span
                  className="entity-dot"
                  style={{
                    background: stateColor(store.config, store.entity(r.id)?.state ?? 'Unknown'),
                  }}
                />
              )}
            </div>
          ))}
        </div>
      )}

      <div className="panel command-box">
        <span className="command-prompt">◈</span>
        <input
          ref={inputRef}
          className="command-input"
          placeholder='Speak to the universe — e.g. "Create Entity Alpha" or "Connect Alpha To Beta"'
          value={value}
          onChange={(e) => {
            setValue(e.target.value)
            setOpen(true)
          }}
          onFocus={() => setOpen(true)}
          onBlur={() => setTimeout(() => setOpen(false), 140)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') submit()
            if (e.key === 'Escape') {
              setValue('')
              setOpen(false)
              ;(e.target as HTMLInputElement).blur()
            }
            if (e.key === 'ArrowDown' && results.length) {
              e.preventDefault()
              onPick(results[0].id)
              setValue('')
              setOpen(false)
            }
          }}
        />
        <span className="command-hint">enter</span>
      </div>

      <div className="command-suggestions">
        {COMMAND_EXAMPLES.slice(0, 7).map((c) => (
          <span
            key={c}
            className="suggestion"
            onMouseDown={(e) => {
              e.preventDefault()
              inputRef.current?.focus()
              setValue(c)
              setOpen(false)
            }}
            onClick={() => {
              inputRef.current?.focus()
              setValue(c)
            }}
            title="Click to load, press Enter to run"
          >
            {c}
          </span>
        ))}
      </div>
    </div>
  )
}
