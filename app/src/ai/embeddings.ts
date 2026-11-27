/**
 * Vector embedding subsystem — local-first.
 *
 * Provider order:
 *   1. Ollama-compatible local inference on 127.0.0.1 (CUDA capable host)
 *   2. Deterministic offline hashed embedding (no network, stable across runs)
 *
 * The embedding layer is deliberately isolated from the renderer: vectors
 * serve the semantic engine (search, agent reasoning, relationship
 * analysis), never rasterisation.
 */

export interface EmbedResult {
  vectors: Float32Array[]
  dim: number
  provider: string
}

const FALLBACK_DIM = 64
const OLLAMA_URL: string =
  (import.meta as any).env?.VITE_OLLAMA_URL ?? 'http://127.0.0.1:11434'

/** Tokenise for the offline path: lowercase, alphanumerics, light stemming. */
function tokens(text: string): string[] {
  return text
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((t) => t.length > 1)
    .map((t) => (t.endsWith('ing') || t.endsWith('es') ? t.slice(0, -3) : t.endsWith('s') ? t.slice(0, -1) : t))
}

/** Stable 32-bit hash (FNV-1a) — identical across processes and platforms. */
function fnv1a(str: string): number {
  let h = 0x811c9dc5
  for (let i = 0; i < str.length; i++) {
    h ^= str.charCodeAt(i)
    h = Math.imul(h, 0x01000193)
  }
  return h >>> 0
}

/** Deterministic hashed bag-of-tokens embedding, L2-normalised. */
export function localEmbed(text: string, dim = FALLBACK_DIM): Float32Array {
  const v = new Float32Array(dim)
  const parts = tokens(text)
  if (!parts.length) {
    const h = fnv1a(text || '∅')
    v[h % dim] = 1
    return v
  }
  for (const tok of parts) {
    const h = fnv1a(tok)
    const i = h % dim
    const sign = h & 0x80000000 ? -1 : 1
    v[i] += sign
    // second feature: character trigram tail, keeps near-miss similarity
    const h2 = fnv1a(tok.slice(-3))
    v[(h2 % dim + 1) % dim] += 0.5
  }
  let norm = 0
  for (let i = 0; i < dim; i++) norm += v[i] * v[i]
  norm = Math.sqrt(norm) || 1
  for (let i = 0; i < dim; i++) v[i] /= norm
  return v
}

let providerCache: string | null = null

/** Wall-clock budget for Ollama across one embed() call. */
const OLLAMA_BUDGET_MS = 2500
/** After a slow/absent Ollama, stop knocking on it for this long. */
const OLLAMA_COOLDOWN_MS = 60_000
let ollamaCooldownUntil = 0

/** One Ollama text embedding, bounded by `timeoutMs`; null on any failure. */
async function ollamaEmbed(text: string, timeoutMs: number): Promise<Float32Array | null> {
  const ctrl = new AbortController()
  const timer = setTimeout(() => ctrl.abort(), Math.max(50, timeoutMs))
  try {
    const res = await fetch(`${OLLAMA_URL}/api/embeddings`, {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ model: 'nomic-embed-text', prompt: text }),
      signal: ctrl.signal,
    })
    if (!res.ok) return null
    const data = await res.json()
    return Array.isArray(data.embedding) && data.embedding.length
      ? new Float32Array(data.embedding)
      : null
  } catch {
    return null
  } finally {
    clearTimeout(timer)
  }
}

/** Embed a batch, preferring local inference when it can answer in budget. */
export async function embed(texts: string[]): Promise<EmbedResult> {
  if (texts.length && Date.now() >= ollamaCooldownUntil) {
    const deadline = Date.now() + OLLAMA_BUDGET_MS
    const vectors: Float32Array[] = []
    for (const text of texts) {
      const remaining = deadline - Date.now()
      if (remaining <= 0) break
      const vec = await ollamaEmbed(text, remaining)
      if (!vec) break
      vectors.push(vec)
    }
    if (vectors.length === texts.length && vectors.length > 0) {
      providerCache = 'ollama:nomic-embed-text'
      return { vectors, dim: vectors[0].length, provider: providerCache }
    }
    ollamaCooldownUntil = Date.now() + OLLAMA_COOLDOWN_MS
  }
  const vectors = texts.map((t) => localEmbed(t))
  providerCache = 'local-hash'
  return { vectors, dim: FALLBACK_DIM, provider: providerCache }
}

export function activeProvider(): string {
  return providerCache ?? 'local-hash'
}

export function cosine(a: Float32Array, b: Float32Array): number {
  const n = Math.min(a.length, b.length)
  let dot = 0
  let na = 0
  let nb = 0
  for (let i = 0; i < n; i++) {
    dot += a[i] * b[i]
    na += a[i] * a[i]
    nb += b[i] * b[i]
  }
  if (!na || !nb) return 0
  return dot / (Math.sqrt(na) * Math.sqrt(nb))
}
