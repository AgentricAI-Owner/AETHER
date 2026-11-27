import { store } from './store'
import type { SearchResult } from './types'

/**
 * Local semantic search. Works with zero network: the universe is the index.
 * Used as the primary path when offline and as a fallback when the embedded
 * store's vector index is unavailable.
 */

function score(haystack: string, needle: string): number {
  if (!haystack || !needle) return 0
  const h = haystack.toLowerCase()
  const n = needle.toLowerCase()
  if (h === n) return 1
  if (h.startsWith(n)) return 0.9
  if (h.includes(n)) return 0.7
  const tokens = n.split(/\s+/).filter(Boolean)
  let hit = 0
  for (const t of tokens) if (h.includes(t)) hit++
  return tokens.length ? (hit / tokens.length) * 0.6 : 0
}

export function localSearch(query: string, limit = 24): SearchResult[] {
  const results: SearchResult[] = []
  for (const e of store.entities.values()) {
    const s = Math.max(
      score(e.name, query),
      score(e.type, query),
      score(e.purpose, query),
      score(JSON.stringify(e.metadata ?? {}), query) * 0.7,
      score(e.state, query) * 0.5,
    )
    if (s > 0) {
      results.push({
        kind: 'entity',
        id: e.id,
        name: e.name,
        type: e.type,
        score: s,
        snippet: `${e.type} · ${e.state}${e.purpose ? ` · ${e.purpose}` : ''}`,
      })
    }
  }
  for (const r of store.relationships.values()) {
    const s = Math.max(score(r.type, query), score(JSON.stringify(r.metadata ?? {}), query) * 0.6)
    if (s > 0.4) {
      const a = store.entity(r.source)?.name ?? r.source
      const b = store.entity(r.target)?.name ?? r.target
      results.push({
        kind: 'relationship',
        id: r.id,
        name: `${a} → ${b}`,
        type: r.type,
        score: s * 0.8,
        snippet: `${r.type} · ${r.state}`,
      })
    }
  }
  results.sort((a, b) => b.score - a.score)
  return results.slice(0, limit)
}

/** Unified search: embedded store first, local mirror always available. */
export async function search(query: string, limit = 24): Promise<SearchResult[]> {
  const local = localSearch(query, limit)
  try {
    const remote = await store.persistence.search(query, limit)
    if (remote.length) {
      const seen = new Set(remote.map((r) => r.id))
      return [...remote, ...local.filter((r) => !seen.has(r.id))].slice(0, limit)
    }
  } catch {
    /* offline: local results are authoritative enough */
  }
  return local
}
