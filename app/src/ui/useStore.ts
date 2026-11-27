import { useEffect, useReducer } from 'react'
import { store } from '../core/store'

/** Re-render the component tree whenever the universe changes. */
export function useUniverse() {
  const [, force] = useReducer((x: number) => x + 1, 0)
  useEffect(() => store.subscribe(() => force()), [])
  return store
}

/** Debounced value, used for search-as-you-type. */
export function useDebounced<T>(value: T, delay = 180): T {
  const [, tick] = useReducer((x: number) => x + 1, 0)
  useEffect(() => {
    const t = setTimeout(() => tick(), delay)
    return () => clearTimeout(t)
  }, [value, delay])
  return value
}
