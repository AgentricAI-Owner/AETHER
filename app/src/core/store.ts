import type {
  AgentMemoryRecord,
  BindingRecord,
  ChangeRecords,
  ConnectionStatus,
  Entity,
  EventRecord,
  EvolutionRecord,
  LineageRecord,
  MessageRecord,
  ObservationRecord,
  OpResponse,
  Operation,
  Relationship,
  RuleRecord,
  StateRecord,
  UniverseConfig,
  UniverseSnapshot,
  ReconstructReport,
} from './types'
import { DEFAULT_CONFIG } from './primitives'
import { nowIso } from './ids'
import { PersistenceEngine } from './persistenceEngine'

/**
 * UniverseStore — the authoritative in-memory projection of semantic reality.
 *
 * The store is not a cache of the rendering layer: it *is* the universe. The
 * renderer only reflects it. Every mutation flows through `dispatch()` as a
 * deterministic semantic operation, is echoed locally for immediacy, then
 * reconciled against the persistence engine's canonical response.
 *
 * Phase 2: the universe is behavioral. Events (P2.4), observations (P2.5),
 * messages (P2.6), bindings (P2.7), rules (P2.8) and agent memory (P2.3) are
 * first-class records here, merged canonically like every other primitive.
 */
export class UniverseStore {
  entities = new Map<string, Entity>()
  relationships = new Map<string, Relationship>()
  states: StateRecord[] = []
  evolutions: EvolutionRecord[] = []
  lineage: LineageRecord[] = []
  config: UniverseConfig = { ...DEFAULT_CONFIG }
  // Phase 2 (P2.3–P2.8): behavioral records.
  events: EventRecord[] = []
  observations: ObservationRecord[] = []
  messages: MessageRecord[] = []
  rules = new Map<string, RuleRecord>()
  bindings = new Map<string, BindingRecord>()
  agentMemory: AgentMemoryRecord[] = []

  revision = 0
  version = 0
  connection: ConnectionStatus = 'connecting'
  lastError: string | null = null

  /** adjacency: entity id -> relationship ids */
  adjacency = new Map<string, Set<string>>()

  private listeners = new Set<(store: UniverseStore) => void>()
  readonly persistence = new PersistenceEngine()

  constructor() {
    this.persistence.onStatus((status) => {
      this.connection = status
      this.emit()
    })
    this.persistence.attachSnapshotProvider(() => this.toSnapshot())
    this.persistence.attachRecordsHandler((records, revision) => this.mergeRecords(records, revision))
  }

  subscribe(fn: (store: UniverseStore) => void): () => void {
    this.listeners.add(fn)
    return () => this.listeners.delete(fn)
  }

  emit(): void {
    this.version++
    for (const fn of this.listeners) fn(this)
  }

  // ---------------------------------------------------------------- queries

  entity(id: string): Entity | undefined {
    return this.entities.get(id)
  }

  /** Resolve an entity by name or id (case-insensitive, forgiving). */
  resolve(ref: string): Entity | undefined {
    if (!ref) return undefined
    const direct = this.entities.get(ref)
    if (direct) return direct
    const needle = ref.trim().toLowerCase()
    let partial: Entity | undefined
    for (const e of this.entities.values()) {
      const n = e.name.toLowerCase()
      if (n === needle) return e
      if (!partial && (n.startsWith(needle) || n.includes(needle))) partial = e
    }
    return partial
  }

  relationshipsOf(id: string): Relationship[] {
    const set = this.adjacency.get(id)
    if (!set) return []
    const out: Relationship[] = []
    for (const rid of set) {
      const r = this.relationships.get(rid)
      if (r) out.push(r)
    }
    return out
  }

  degree(id: string): number {
    return this.adjacency.get(id)?.size ?? 0
  }

  statesOf(subjectId: string): StateRecord[] {
    return this.states.filter((s) => s.subject_id === subjectId)
  }

  lineageOf(entityId: string): LineageRecord[] {
    return this.lineage.filter((l) => l.entity_id === entityId)
  }

  evolutionsOf(entityId: string): EvolutionRecord[] {
    return this.evolutions.filter((e) => e.entity_id === entityId)
  }

  // ------------------------------------------------ behavioral queries (P2)

  /** Events concerning one subject, oldest first (P2.4). */
  eventsOf(subjectId: string): EventRecord[] {
    return this.events.filter((e) => e.subject_id === subjectId)
  }

  /** Messages involving an agent on either side, oldest first (P2.6). */
  messagesOf(agentId: string): MessageRecord[] {
    return this.messages.filter((m) => m.from_agent === agentId || m.to_agent === agentId)
  }

  /** Bindings attached to an identity (P2.7) — manifestations. */
  bindingsOf(entityId: string): BindingRecord[] {
    return [...this.bindings.values()].filter((b) => b.entity_id === entityId)
  }

  /** Persisted memory of one agent (P2.3). */
  memoryOf(agentId: string): AgentMemoryRecord[] {
    return this.agentMemory.filter((m) => m.agent_id === agentId)
  }

  /** Observations recorded by an observer (P2.5). */
  observationsBy(observerId: string): ObservationRecord[] {
    return this.observations.filter((o) => o.observer_id === observerId)
  }

  /** Observations about an observed identity (P2.5). */
  observationsOf(observedId: string): ObservationRecord[] {
    return this.observations.filter((o) => o.observed_id === observedId)
  }

  /** All rules, deterministic id order (P2.8). */
  rulesList(): RuleRecord[] {
    return [...this.rules.values()].sort((a, b) => a.id.localeCompare(b.id))
  }

  /** Every Agent identity (Enhancement C). */
  agents(): Entity[] {
    return [...this.entities.values()].filter((e) => e.type === 'Agent')
  }

  counts() {
    return {
      entities: this.entities.size,
      relationships: this.relationships.size,
      states: this.states.length,
      evolutions: this.evolutions.length,
      lineage: this.lineage.length,
      events: this.events.length,
      observations: this.observations.length,
      messages: this.messages.length,
      rules: this.rules.size,
      bindings: this.bindings.size,
      agent_memory: this.agentMemory.length,
    }
  }

  // ------------------------------------------------------------- snapshots

  applySnapshot(snap: UniverseSnapshot): void {
    this.entities.clear()
    this.relationships.clear()
    this.adjacency.clear()
    for (const e of snap.entities) this.entities.set(e.id, e)
    for (const r of snap.relationships) this.addRelationshipIndex(r)
    this.states = snap.states ?? []
    this.evolutions = snap.evolutions ?? []
    this.lineage = snap.lineage ?? []
    // Phase 2 (P2.3–P2.8)
    this.events = snap.events ?? []
    this.observations = snap.observations ?? []
    this.messages = snap.messages ?? []
    this.rules = new Map((snap.rules ?? []).map((r) => [r.id, r]))
    this.bindings = new Map((snap.bindings ?? []).map((b) => [b.id, b]))
    this.agentMemory = snap.agent_memory ?? []
    if (snap.config) this.config = { ...DEFAULT_CONFIG, ...snap.config }
    this.revision = snap.revision ?? this.revision
    this.emit()
  }

  toSnapshot(): UniverseSnapshot {
    return {
      revision: this.revision,
      primitives: this.config.primitives,
      config: this.config,
      entities: [...this.entities.values()],
      relationships: [...this.relationships.values()],
      states: this.states,
      evolutions: this.evolutions,
      lineage: this.lineage,
      // Phase 2 (P2.3–P2.8): behavioral records mirror with the universe.
      events: this.events,
      observations: this.observations,
      messages: this.messages,
      rules: [...this.rules.values()],
      bindings: [...this.bindings.values()],
      agent_memory: this.agentMemory,
    }
  }

  /** Merge canonical rows returned by the persistence engine. */
  mergeRecords(records: Partial<ChangeRecords>, revision?: number): void {
    if (records.entities) for (const e of records.entities) this.entities.set(e.id, e)
    if (records.relationships) for (const r of records.relationships) this.addRelationshipIndex(r)
    // Deletions are applied last: a removed subject must not survive the
    // merge, and its dead row must never be resurrected from the response.
    if (records.deleted?.length) {
      for (const d of records.deleted) {
        this.removeLocal(d.kind === 'relationship' ? 'delete_relationship' : 'delete_entity', d.id)
      }
    }
    if (records.states?.length) {
      const known = new Set(this.states.map((s) => s.id))
      for (const s of records.states) if (!known.has(s.id)) this.states.push(s)
    }
    if (records.evolutions?.length) {
      const known = new Set(this.evolutions.map((e) => e.id))
      for (const e of records.evolutions) if (!known.has(e.id)) this.evolutions.push(e)
    }
    if (records.lineage?.length) {
      const known = new Set(this.lineage.map((l) => l.id))
      for (const l of records.lineage) if (!known.has(l.id)) this.lineage.push(l)
    }
    // Phase 2 (P2.3–P2.8): canonical behavioral records.
    if (records.events?.length) {
      const known = new Set(this.events.map((e) => e.id))
      for (const e of records.events) if (!known.has(e.id)) this.events.push(e)
      this.events.sort((a, b) => a.seq - b.seq)
    }
    if (records.observations?.length) {
      const known = new Set(this.observations.map((o) => o.id))
      for (const o of records.observations) if (!known.has(o.id)) this.observations.push(o)
    }
    if (records.messages?.length) {
      const known = new Set(this.messages.map((m) => m.id))
      for (const m of records.messages) if (!known.has(m.id)) this.messages.push(m)
    }
    if (records.rules?.length) {
      // Rules are upserts: fire_count / enabled change over the rule's life.
      for (const r of records.rules) this.rules.set(r.id, r)
    }
    if (records.bindings?.length) {
      for (const b of records.bindings) this.bindings.set(b.id, b)
    }
    if (records.agent_memory?.length) {
      const known = new Set(this.agentMemory.map((m) => m.id))
      for (const m of records.agent_memory) if (!known.has(m.id)) this.agentMemory.push(m)
    }
    if (records.deleted?.length) {
      for (const d of records.deleted) {
        if (d.kind === 'binding') this.bindings.delete(d.id)
        else if (d.kind === 'rule') this.rules.delete(d.id)
        else if (d.kind === 'agent_memory')
          this.agentMemory = this.agentMemory.filter((m) => m.id !== d.id)
      }
    }
    if (typeof revision === 'number') this.revision = revision
    this.emit()
  }

  removeLocal(kind: string, id: string): void {
    if (kind === 'delete_entity') {
      this.entities.delete(id)
      for (const rid of [...(this.adjacency.get(id) ?? [])]) {
        this.relationships.delete(rid)
        for (const set of this.adjacency.values()) set.delete(rid)
      }
      this.adjacency.delete(id)
    } else if (kind === 'delete_relationship') {
      this.relationships.delete(id)
      for (const set of this.adjacency.values()) set.delete(id)
    }
    this.emit()
  }

  private addRelationshipIndex(r: Relationship): void {
    this.relationships.set(r.id, r)
    if (!this.adjacency.has(r.source)) this.adjacency.set(r.source, new Set())
    if (!this.adjacency.has(r.target)) this.adjacency.set(r.target, new Set())
    this.adjacency.get(r.source)!.add(r.id)
    this.adjacency.get(r.target)!.add(r.id)
  }

  // ------------------------------------------------------------- dispatch

  /**
   * Execute deterministic semantic operations.
   * Local echo first (real-time feel), persistence engine reconciles after.
   */
  async dispatch(ops: Operation[]): Promise<OpResponse | null> {
    if (!ops.length) return null
    for (const op of ops) this.echo(op)
    try {
      const res = await this.persistence.push(ops)
      if (res?.records) this.mergeRecords(res.records, res.revision)
      const failed = res?.results?.filter((r) => !r.ok) ?? []
      if (failed.length) {
        this.lastError = failed[0].error ?? 'operation failed'
        await this.resync()
      } else {
        this.lastError = null
      }
      this.emit()
      return res
    } catch (err) {
      this.lastError = err instanceof Error ? err.message : String(err)
      // Offline: keep working against the local mirror.
      this.emit()
      return null
    }
  }

  /** Optimistic local application so the universe responds instantly. */
  private echo(op: Operation): void {
    const p = op.payload as any
    const t = nowIso()
    switch (op.kind) {
      case 'create_entity': {
        const prev = this.entities.get(p.id)
        if (prev) return
        const entity: Entity = {
          id: p.id,
          name: p.name,
          type: p.type ?? 'Node',
          purpose: p.purpose ?? '',
          state: p.state ?? 'Active',
          metadata: p.metadata ?? {},
          representation: {
            x: p.x ?? 0,
            y: p.y ?? 0,
            size: p.size ?? 1,
            shape: p.shape ?? 'orb',
            color: p.color ?? null,
            hidden: false,
          },
          lineage: {
            generation: 0,
            ancestry: [],
            origin: p.origin ?? 'user',
            purpose_history: p.purpose ? [p.purpose] : [],
          },
          created_at: t,
          updated_at: t,
        }
        this.entities.set(entity.id, entity)
        break
      }
      case 'create_relationship': {
        // Echoed synchronously: the relationship must be in the store the
        // moment the op is dispatched, otherwise callers see a failure for a
        // relationship that is actually being created.
        const rel: Relationship = {
          id: p.id,
          type: p.type,
          source: p.source,
          target: p.target,
          state: p.state ?? 'Active',
          metadata: p.metadata ?? {},
          health: p.health ?? 1,
          created_at: t,
          updated_at: t,
        }
        this.addRelationshipIndex(rel)
        break
      }
      case 'update_entity': {
        const e = this.entities.get(p.id)
        if (e) Object.assign(e, p.patch, { updated_at: t })
        break
      }
      case 'move_entity': {
        const e = this.entities.get(p.id)
        if (e) {
          e.representation = { ...e.representation, x: p.x, y: p.y }
          e.updated_at = t
        }
        break
      }
      case 'set_state': {
        const subject =
          p.subject_type === 'relationship'
            ? this.relationships.get(p.subject_id)
            : this.entities.get(p.subject_id)
        if (subject) {
          const from = subject.state
          subject.state = p.state
          subject.updated_at = t
          this.states.push({
            id: `st_local_${this.states.length}_${Date.now()}`,
            subject_type: p.subject_type ?? 'entity',
            subject_id: p.subject_id,
            from_state: from,
            to_state: p.state,
            reason: p.reason ?? null,
            at: t,
          })
        }
        break
      }
      case 'delete_entity':
      case 'delete_relationship':
        this.removeLocal(op.kind, p.id)
        break
      case 'evolve_entity': {
        const e = this.entities.get(p.id)
        if (e) {
          const patch = p.patch ?? {}
          if (patch.roles) e.metadata = { ...e.metadata, roles: patch.roles }
          if (patch.capabilities) e.metadata = { ...e.metadata, capabilities: patch.capabilities }
          for (const k of ['name', 'type', 'purpose'] as const) {
            if (patch[k] !== undefined) {
              if (k === 'purpose') e.lineage.purpose_history.push(String(patch.purpose))
              ;(e as any)[k] = patch[k]
            }
          }
          if (patch.metadata) e.metadata = { ...e.metadata, ...patch.metadata }
          e.lineage.generation += 1
          e.updated_at = t
          this.evolutions.push({
            id: `evo_local_${this.evolutions.length}_${Date.now()}`,
            entity_id: e.id,
            generation: e.lineage.generation,
            change: patch,
            note: p.note ?? null,
            at: t,
          })
        }
        break
      }
      // ---- Phase 2 echoes: optimistic only; canonical merge reconciles. ----
      case 'update_relationship': {
        const r = this.relationships.get(p.id)
        if (r && p.patch) Object.assign(r, p.patch, { updated_at: t })
        break
      }
      case 'create_binding': {
        if (p.id) {
          this.bindings.set(p.id, {
            id: p.id,
            entity_id: p.entity_id,
            kind: p.kind,
            identifier: p.identifier,
            state: p.state ?? 'Active',
            metadata: p.metadata ?? {},
            created_at: t,
            updated_at: t,
          })
        }
        break
      }
      case 'delete_binding':
        if (p.id) this.bindings.delete(p.id)
        break
      case 'send_message': {
        const msg: MessageRecord = {
          id: p.id ?? `msg_local_${this.messages.length}_${Date.now()}`,
          from_agent: p.from,
          to_agent: p.to,
          subject: p.subject ?? '',
          body: p.body,
          metadata: p.metadata ?? {},
          thread_id: p.thread_id ?? '',
          created_at: t,
        }
        this.messages.push(msg)
        break
      }
      case 'record_observation': {
        this.observations.push({
          id: `obs_local_${this.observations.length}_${Date.now()}`,
          observer_id: p.observer_id,
          observed_id: p.observed_id,
          relationship_id: '',
          summary: p.note ?? '',
          data: {},
          at: t,
        })
        break
      }
      case 'add_agent_memory': {
        this.agentMemory.push({
          id: `mem_local_${this.agentMemory.length}_${Date.now()}`,
          agent_id: p.agent_id,
          kind: p.kind ?? 'note',
          content: p.content,
          metadata: p.metadata ?? {},
          at: t,
        })
        break
      }
      case 'create_rule': {
        if (p.id) {
          this.rules.set(p.id, {
            id: p.id,
            name: p.name,
            enabled: p.enabled ?? true,
            trigger: p.trigger,
            actions: p.actions,
            created_at: t,
            updated_at: t,
            fire_count: 0,
            last_fired_at: null,
          })
        }
        break
      }
      case 'update_rule': {
        const rule = this.rules.get(p.id)
        if (rule && p.patch) Object.assign(rule, p.patch, { updated_at: t })
        break
      }
      case 'delete_rule':
        if (p.id) this.rules.delete(p.id)
        break
      default:
        break
    }
    this.emit()
  }

  /** Pull canonical state after a partial failure. */
  async resync(): Promise<void> {
    try {
      const snap = await this.persistence.fetchUniverse()
      if (snap) this.applySnapshot(snap)
    } catch {
      /* offline: keep the local mirror */
    }
    this.emit()
  }

  async hydrate(): Promise<void> {
    await this.persistence.connect(async (snap) => this.applySnapshot(snap))
    this.emit()
  }

  async reconstruct(): Promise<ReconstructReport | null> {
    const report = await this.persistence.reconstruct()
    await this.resync()
    return report
  }
}

export const store = new UniverseStore()
