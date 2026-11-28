import type {
  AgentsResponse,
  BindingsResponse,
  ChangeRecords,
  DerivedHistory,
  EventsResponse,
  GpuReport,
  HealthReport,
  HistoryIndex,
  IngestReport,
  MessagesResponse,
  ObservationRecord,
  ObservationsResponse,
  Operation,
  OpResponse,
  ReplayResponse,
  ReconstructReport,
  RulesResponse,
  SearchResult,
  UniverseSnapshot,
} from './types'

/**
 * PersistenceEngine — the Persistence primitive in executable form.
 *
 * Strategy (local-first, offline-first, no SaaS):
 *   1. Remote embedded store: FastAPI + SQLite running on 127.0.0.1.
 *   2. Local mirror: IndexedDB snapshot + pending operation queue, used
 *      automatically whenever the embedded store is unreachable, so the
 *      universe survives process death, network loss and OS replacement.
 *   3. Reconciliation: queued operations are replayed once the embedded
 *      store returns, which is how Identity survives manifestation loss.
 */

const API_BASE: string =
  (import.meta as any).env?.VITE_AETHER_API ?? '/api'

const DB_NAME = 'aether-genesis'
const STORE_NAME = 'kv'
const SNAPSHOT_KEY = 'universe-snapshot'
const QUEUE_KEY = 'pending-ops'

type Status = 'connecting' | 'remote' | 'local-mirror' | 'offline'

function openDb(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    if (typeof indexedDB === 'undefined') return resolve(null)
    try {
      const req = indexedDB.open(DB_NAME, 1)
      req.onupgradeneeded = () => {
        const db = req.result
        if (!db.objectStoreNames.contains(STORE_NAME)) db.createObjectStore(STORE_NAME)
      }
      req.onsuccess = () => resolve(req.result)
      req.onerror = () => resolve(null)
      req.onblocked = () => resolve(null)
    } catch {
      resolve(null)
    }
  })
}

async function idbPut(key: string, value: unknown): Promise<void> {
  const db = await openDb()
  if (!db) return
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      tx.objectStore(STORE_NAME).put(value, key)
      tx.oncomplete = () => resolve()
      tx.onerror = () => resolve()
    } catch {
      resolve()
    }
  })
}

async function idbGet<T>(key: string): Promise<T | null> {
  const db = await openDb()
  if (!db) return null
  return new Promise<T | null>((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, 'readonly')
      const req = tx.objectStore(STORE_NAME).get(key)
      req.onsuccess = () => resolve((req.result as T) ?? null)
      req.onerror = () => resolve(null)
    } catch {
      resolve(null)
    }
  })
}

async function idbDelete(key: string): Promise<void> {
  const db = await openDb()
  if (!db) return
  await new Promise<void>((resolve) => {
    try {
      const tx = db.transaction(STORE_NAME, 'readwrite')
      tx.objectStore(STORE_NAME).delete(key)
      tx.oncomplete = () => resolve()
      tx.onerror = () => resolve()
    } catch {
      resolve()
    }
  })
}

export class PersistenceEngine {
  status: Status = 'connecting'
  storagePath = ''
  revision = 0

  private statusListeners = new Set<(s: Status) => void>()
  private queue: Operation[] = []
  private mirrorTimer: ReturnType<typeof setTimeout> | null = null
  private snapshotProvider: (() => UniverseSnapshot) | null = null
  /** Snapshot applier kept so a reconnect can refresh the store later. */
  private applySnapshotCb: ((snap: UniverseSnapshot) => void) | null = null
  /** Canonical-records sink: replayed operations must reconcile the store. */
  private recordsHandler: ((records: Partial<ChangeRecords>, revision?: number) => void) | null = null
  /** Operations currently being written to the store. */
  private inFlight = 0

  onStatus(fn: (s: Status) => void): () => void {
    this.statusListeners.add(fn)
    return () => this.statusListeners.delete(fn)
  }

  private setStatus(s: Status): void {
    if (this.status === s) return
    this.status = s
    for (const fn of this.statusListeners) fn(s)
  }

  /** Provide a way for the engine to capture local snapshots for mirroring. */
  attachSnapshotProvider(fn: () => UniverseSnapshot): void {
    this.snapshotProvider = fn
  }

  /**
   * Receive the canonical records of replayed operations. Without this, a
   * queue that is flushed after a reconnect would leave the store showing
   * only the optimistic local echo.
   */
  attachRecordsHandler(fn: (records: Partial<ChangeRecords>, revision?: number) => void): void {
    this.recordsHandler = fn
  }

  private async json<T>(path: string, init?: RequestInit, timeoutMs = 4000): Promise<T> {
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), timeoutMs)
    try {
      const res = await fetch(`${API_BASE}${path}`, {
        ...init,
        signal: ctrl.signal,
        headers: { 'content-type': 'application/json', ...(init?.headers ?? {}) },
      })
      if (!res.ok) throw new Error(`${path} -> HTTP ${res.status}`)
      return (await res.json()) as T
    } finally {
      clearTimeout(timer)
    }
  }

  /**
   * Establish persistence: embedded SQLite first, IndexedDB mirror second.
   * Never throws — a universe that cannot be loaded still opens.
   */
  async connect(apply: (snap: UniverseSnapshot) => void): Promise<void> {
    this.applySnapshotCb = apply
    try {
      const snap = await this.json<UniverseSnapshot>('/universe')
      this.setStatus('remote')
      this.revision = snap.revision ?? 0
      apply(snap)
      await this.flushQueue()
      // Keep the embedded store watched: a healthy keep-alive both detects a
      // store that died mid-session and picks up changes made elsewhere.
      this.retryDelayMs = 4000
      this.scheduleRetry(apply, PersistenceEngine.KEEPALIVE_MS)
      return
    } catch {
      /* embedded store unavailable — fall back to the local mirror */
    }

    const mirror = await idbGet<UniverseSnapshot>(SNAPSHOT_KEY)
    this.queue = (await idbGet<Operation[]>(QUEUE_KEY)) ?? []
    if (mirror) {
      this.setStatus('local-mirror')
      apply(mirror)
    } else {
      this.setStatus('offline')
    }
    this.scheduleRetry(apply)
  }

  private retryTimer: ReturnType<typeof setTimeout> | null = null
  /** Backoff while the embedded store is unreachable (4s → 8s → … → 30s). */
  private retryDelayMs = 4000
  private static readonly RETRY_MAX_MS = 30000
  /** Keep-alive cadence once the store is reachable again. */
  private static readonly KEEPALIVE_MS = 60000

  private scheduleRetry(
    apply: (snap: UniverseSnapshot) => void,
    delayMs: number = this.retryDelayMs,
  ): void {
    if (this.retryTimer) clearTimeout(this.retryTimer)
    this.retryTimer = setTimeout(() => void this.reconnect(apply), delayMs)
  }

  private async reconnect(apply: (snap: UniverseSnapshot) => void): Promise<void> {
    try {
      const snap = await this.json<UniverseSnapshot>('/universe', undefined, 2000)
      this.setStatus('remote')
      const remoteRevision = snap.revision ?? 0
      const movedOn = remoteRevision !== this.revision
      this.revision = remoteRevision
      await this.flushQueue()
      // Re-apply only when local work is fully flushed *and* the store moved
      // on: a healthy keep-alive must never clobber the open workspace, and a
      // stalled queue must never be overwritten by a foreign snapshot. An
      // operation that is still in flight owns the newest local truth.
      if (movedOn && !this.queue.length && this.inFlight === 0) apply(snap)
      this.retryDelayMs = 4000
      this.scheduleRetry(apply, PersistenceEngine.KEEPALIVE_MS)
    } catch {
      this.retryDelayMs = Math.min(this.retryDelayMs * 2, PersistenceEngine.RETRY_MAX_MS)
      this.scheduleRetry(apply)
    }
  }

  /** Push deterministic operations to the authoritative store. */
  async push(ops: Operation[]): Promise<OpResponse | null> {
    if (!ops.length) return null
    if (this.status === 'remote') {
      try {
        this.inFlight++
        const res = await this.json<OpResponse>(
          '/operations',
          { method: 'POST', body: JSON.stringify({ ops }) },
          8000,
        )
        this.revision = res.revision
        await this.mirrorLocal()
        return res
      } catch {
        this.setStatus('local-mirror')
        this.armReconnect()
      } finally {
        this.inFlight = Math.max(0, this.inFlight - 1)
      }
    }
    // Queue locally — Identity survives disconnection.
    this.queue.push(...ops)
    await idbPut(QUEUE_KEY, this.queue)
    await this.mirrorLocal()
    return null
  }

  /**
   * Schedule a reconnect attempt. A store that dies mid-session must be
   * noticed and recovered without reloading the page, otherwise queued work
   * would sit in IndexedDB until the user happens to refresh.
   */
  private armReconnect(): void {
    if (!this.applySnapshotCb) return
    if (this.retryTimer) return
    this.scheduleRetry(this.applySnapshotCb)
  }

  private async flushQueue(): Promise<void> {
    if (!this.queue.length) return
    const pending = this.queue
    this.queue = []
    await idbPut(QUEUE_KEY, this.queue)
    try {
      const res = await this.json<OpResponse>(
        '/operations',
        { method: 'POST', body: JSON.stringify({ ops: pending }) },
        8000,
      )
      this.revision = res.revision
      // Replayed operations must reconcile the store, not just land on the
      // server: the canonical rows replace the optimistic local echo.
      if (res?.records) this.recordsHandler?.(res.records, res.revision)
      await idbDelete(QUEUE_KEY)
    } catch {
      this.queue = [...pending, ...this.queue]
      await idbPut(QUEUE_KEY, this.queue)
      this.setStatus('local-mirror')
      this.armReconnect()
    }
  }

  private async mirrorLocal(): Promise<void> {
    if (!this.snapshotProvider) return
    if (this.mirrorTimer) clearTimeout(this.mirrorTimer)
    this.mirrorTimer = setTimeout(async () => {
      try {
        await idbPut(SNAPSHOT_KEY, this.snapshotProvider!())
      } catch {
        /* storage unavailable — non fatal */
      }
    }, 350)
  }

  async fetchUniverse(): Promise<UniverseSnapshot | null> {
    try {
      const snap = await this.json<UniverseSnapshot>('/universe', undefined, 3000)
      this.setStatus('remote')
      await this.flushQueue()
      return snap
    } catch {
      return null
    }
  }

  async reconstruct(): Promise<ReconstructReport | null> {
    try {
      return await this.json<ReconstructReport>('/reconstruct', { method: 'POST', body: '{}' }, 15000)
    } catch {
      return null
    }
  }

  async health(): Promise<HealthReport | null> {
    try {
      return await this.json<HealthReport>('/health', undefined, 2000)
    } catch {
      return null
    }
  }

  async gpu(): Promise<GpuReport | null> {
    try {
      return await this.json<GpuReport>('/gpu', undefined, 3000)
    } catch {
      return null
    }
  }

  async search(q: string, limit = 24): Promise<SearchResult[]> {
    try {
      const res = await this.json<{ results: SearchResult[] }>(
        `/search?q=${encodeURIComponent(q)}&limit=${limit}`,
        undefined,
        3000,
      )
      return res.results ?? []
    } catch {
      return []
    }
  }

  async embed(texts: string[]): Promise<{ embeddings: number[][]; dim: number; provider: string } | null> {
    try {
      return await this.json('/embed', { method: 'POST', body: JSON.stringify({ texts }) }, 6000)
    } catch {
      return null
    }
  }

  async exportUniverse(): Promise<UniverseSnapshot | null> {
    try {
      const res = await this.json<{ universe: UniverseSnapshot }>('/export', undefined, 8000)
      return res.universe
    } catch {
      return null
    }
  }

  async importUniverse(universe: UniverseSnapshot): Promise<boolean> {
    try {
      await this.json('/import', { method: 'POST', body: JSON.stringify({ universe }) }, 15000)
      return true
    } catch {
      return false
    }
  }

  // ------------------------------------------------------------------ //
  // Phase 2 read-only behavioral endpoints (viewing never mutates).
  // ------------------------------------------------------------------ //

  /** P2.4 — persisted event log, optionally filtered, newest last. */
  async fetchEvents(
    filter: { kind?: string; subject_id?: string; subject_type?: string; revision?: number; limit?: number } = {},
  ): Promise<EventsResponse | null> {
    try {
      const params = new URLSearchParams()
      if (filter.kind) params.set('kind', filter.kind)
      if (filter.subject_id) params.set('subject_id', filter.subject_id)
      if (filter.subject_type) params.set('subject_type', filter.subject_type)
      if (filter.revision !== undefined) params.set('revision', String(filter.revision))
      params.set('limit', String(filter.limit ?? 500))
      return await this.json<EventsResponse>(`/events?${params}`, undefined, 4000)
    } catch {
      return null
    }
  }

  /** P2.4/Enh A — full ordered event replay for the historical timeline. */
  async fetchReplay(limit = 2000): Promise<ReplayResponse | null> {
    try {
      return await this.json<ReplayResponse>(`/events/replay?limit=${limit}`, undefined, 5000)
    } catch {
      return null
    }
  }

  /** P2.5 — recorded observations. */
  async fetchObservations(
    filter: { observer_id?: string; observed_id?: string } = {},
  ): Promise<ObservationsResponse | null> {
    try {
      const params = new URLSearchParams()
      if (filter.observer_id) params.set('observer_id', filter.observer_id)
      if (filter.observed_id) params.set('observed_id', filter.observed_id)
      return await this.json<ObservationsResponse>(`/observations?${params}`, undefined, 4000)
    } catch {
      return null
    }
  }

  /** P2.6 — agent communication history. */
  async fetchMessages(filter: { agent_id?: string; thread_id?: string; limit?: number } = {}): Promise<MessagesResponse | null> {
    try {
      const params = new URLSearchParams()
      if (filter.agent_id) params.set('agent_id', filter.agent_id)
      if (filter.thread_id) params.set('thread_id', filter.thread_id)
      params.set('limit', String(filter.limit ?? 200))
      return await this.json<MessagesResponse>(`/messages?${params}`, undefined, 4000)
    } catch {
      return null
    }
  }

  /** P2.7 — infrastructure bindings. */
  async fetchBindings(filter: { entity_id?: string; kind?: string } = {}): Promise<BindingsResponse | null> {
    try {
      const params = new URLSearchParams()
      if (filter.entity_id) params.set('entity_id', filter.entity_id)
      if (filter.kind) params.set('kind', filter.kind)
      return await this.json<BindingsResponse>(`/bindings?${params}`, undefined, 4000)
    } catch {
      return null
    }
  }

  /** P2.8 — semantic automation rules. */
  async fetchRules(enabled?: boolean): Promise<RulesResponse | null> {
    try {
      const suffix = enabled === undefined ? '' : `?enabled=${enabled ? 1 : 0}`
      return await this.json<RulesResponse>(`/rules${suffix}`, undefined, 4000)
    } catch {
      return null
    }
  }

  /** Enh B — revision index of the event log. */
  async fetchHistoryIndex(): Promise<HistoryIndex | null> {
    try {
      return await this.json<HistoryIndex>('/history', undefined, 4000)
    } catch {
      return null
    }
  }

  /** Enh B — the universe derived at a past revision (read-only). */
  async fetchHistoryAt(revision: number): Promise<DerivedHistory | null> {
    try {
      return await this.json<DerivedHistory>(`/history?revision=${revision}`, undefined, 5000)
    } catch {
      return null
    }
  }

  /** Enh C — agent behavioral profiles. */
  async fetchAgents(): Promise<AgentsResponse | null> {
    try {
      return await this.json<AgentsResponse>('/agents', undefined, 5000)
    } catch {
      return null
    }
  }

  // ------------------------------------------------------------------ //
  // Phase 2.1 — Universal Semantic Ingestion
  // ------------------------------------------------------------------ //

  /** Ingest external content in any supported format (the format is not the identity). */
  async ingest(content: string, format?: string): Promise<IngestReport | null> {
    try {
      return await this.json<IngestReport>(
        '/ingest',
        { method: 'POST', body: JSON.stringify({ content, format: format || undefined }) },
        20000,
      )
    } catch {
      return null
    }
  }

  /** Dry-run ingestion: canonical record without persistence. */
  async ingestPreview(content: string, format?: string): Promise<IngestReport | null> {
    try {
      return await this.json<IngestReport>(
        '/ingest/preview',
        { method: 'POST', body: JSON.stringify({ content, format: format || undefined }) },
        20000,
      )
    } catch {
      return null
    }
  }
}
