/**
 * AETHER Core Types
 *
 * The universe is defined by five immutable primitives:
 *   Identity, Relationship, State, Evolution, Persistence.
 *
 * Everything in this file derives from those five. There is no concept in
 * AETHER that is not one of them, or a combination of them.
 */

/** The five immutable primitives of the universe. */
export type Primitive = 'Identity' | 'Relationship' | 'State' | 'Evolution' | 'Persistence'

export const PRIMITIVES: readonly Primitive[] = [
  'Identity',
  'Relationship',
  'State',
  'Evolution',
  'Persistence',
] as const

/** Graphical manifestation of an entity. Manifestations are replaceable. */
export interface Representation {
  x: number
  y: number
  size: number
  shape: string
  color: string | null
  hidden: boolean
}

/** Lineage information — part of Identity, survives manifestation loss. */
export interface LineageInfo {
  generation: number
  ancestry: string[]
  origin: 'genesis' | 'user' | 'reconstruction' | 'import'
  purpose_history: string[]
}

/** Identity + State + Evolution + Relationship registry for one entity. */
export interface Entity {
  id: string
  name: string
  type: string
  purpose: string
  state: string
  metadata: Record<string, unknown>
  representation: Representation
  lineage: LineageInfo
  created_at: string
  updated_at: string
}

/** Relationships are independent semantic objects, never mere metadata. */
export interface Relationship {
  id: string
  type: string
  source: string
  target: string
  state: string
  metadata: Record<string, unknown>
  health: number
  created_at: string
  updated_at: string
}

/** A recorded state transition — State history. */
export interface StateRecord {
  id: string
  subject_type: 'entity' | 'relationship'
  subject_id: string
  from_state: string | null
  to_state: string
  reason: string | null
  at: string
}

/** A recorded adaptation — Evolution history, identity preserved. */
export interface EvolutionRecord {
  id: string
  entity_id: string
  /** Phase 2 (P2.1): 'entity' (default) or 'relationship'. */
  subject_type?: string
  generation: number
  change: Record<string, unknown>
  note: string | null
  at: string
}

/** Lineage / reconstruction events — Persistence history. */
export interface LineageRecord {
  id: string
  entity_id: string | null
  phase: string
  note: string | null
  at: string
}

export interface UniverseConfig {
  primitives: Primitive[]
  relationship_types: string[]
  states: string[]
  state_colors: Record<string, string>
  relationship_colors: Record<string, string>
  default_entity_types: string[]
  /** Phase 2 (Enhancement D / P2.7). */
  health_states?: string[]
  binding_kinds?: string[]
}

export interface UniverseSnapshot {
  revision: number
  primitives: Primitive[]
  config: UniverseConfig
  entities: Entity[]
  relationships: Relationship[]
  states: StateRecord[]
  evolutions: EvolutionRecord[]
  lineage: LineageRecord[]
  /** Phase 2 first-class collections (P2.4–P2.8). */
  events?: EventRecord[]
  observations?: ObservationRecord[]
  messages?: MessageRecord[]
  rules?: RuleRecord[]
  bindings?: BindingRecord[]
  agent_memory?: AgentMemoryRecord[]
}

/**
 * P2.4 — a persisted semantic event. Events are first-class records carrying
 * the post-mutation row; the historical timeline derives from them (Enh B).
 */
export interface EventRecord {
  seq: number
  id: string
  kind: string
  subject_type: string
  subject_id: string
  actor: string | null
  data: Record<string, unknown>
  revision: number
  at: string
}

/** P2.5 — a recorded observation (subscription-gated, durable history). */
export interface ObservationRecord {
  id: string
  observer_id: string
  observed_id: string
  relationship_id: string
  summary: string
  data: Record<string, unknown>
  at: string
}

/** P2.6 — agent-to-agent communication. History; survives identity deletion. */
export interface MessageRecord {
  id: string
  from_agent: string
  to_agent: string
  subject: string
  body: string
  metadata: Record<string, unknown>
  thread_id: string
  created_at: string
}

/** P2.8 — a semantic automation rule. */
export interface RuleRecord {
  id: string
  name: string
  enabled: boolean | number
  trigger: { kind: 'on_event' | 'state_is'; event?: string; state?: string; subject_type?: string }
  actions: Array<{ kind: string; [key: string]: unknown }>
  created_at: string
  updated_at: string
  fire_count: number
  last_fired_at: string | null
}

/** P2.7 — an infrastructure binding. A manifestation of an identity. */
export interface BindingRecord {
  id: string
  entity_id: string
  kind: string
  identifier: string
  state: string
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

/** P2.3 — persisted agent memory, keyed by the agent's identity id. */
export interface AgentMemoryRecord {
  id: string
  agent_id: string
  kind: string
  content: string
  metadata: Record<string, unknown>
  at: string
}

/** Deterministic semantic operations. Conversational input compiles to these. */
export type OpKind =
  | 'create_entity'
  | 'update_entity'
  | 'delete_entity'
  | 'move_entity'
  | 'set_state'
  | 'create_relationship'
  | 'update_relationship'
  | 'delete_relationship'
  | 'evolve_entity'
  | 'reconstruct'
  // Phase 2 (P2.3–P2.8)
  | 'send_message'
  | 'record_observation'
  | 'create_binding'
  | 'delete_binding'
  | 'add_agent_memory'
  | 'create_rule'
  | 'update_rule'
  | 'delete_rule'
  | 'evaluate_rules'

export interface Operation {
  id: string
  kind: OpKind
  payload: Record<string, unknown>
}

export interface OpResult {
  id: string
  ok: boolean
  error: string | null
}

export interface ChangeRecords {
  entities: Entity[]
  relationships: Relationship[]
  states: StateRecord[]
  evolutions: EvolutionRecord[]
  lineage: LineageRecord[]
  /** Phase 2 (P2.4–P2.8) */
  events?: EventRecord[]
  observations?: ObservationRecord[]
  messages?: MessageRecord[]
  rules?: RuleRecord[]
  bindings?: BindingRecord[]
  agent_memory?: AgentMemoryRecord[]
  /**
   * Subjects removed by the batch. The server reports deletions separately so
   * a canonical merge can drop them instead of re-adding the dead rows.
   * Phase 2 adds manifestations (bindings, agent_memory) and rules.
   */
  deleted?: { kind: 'entity' | 'relationship' | 'binding' | 'agent_memory' | 'rule'; id: string }[]
}

export interface OpResponse {
  ok: boolean
  revision: number
  results: OpResult[]
  records: ChangeRecords
}

export interface ReconstructPhase {
  phase: string
  ok: boolean
  recovered: number
  issues: string[]
}

export interface ReconstructReport {
  ok: boolean
  phases: ReconstructPhase[]
  identity_continuity: boolean
  summary: string
}

export interface HealthReport {
  ok: boolean
  version: string
  engine: string
  storage_path: string
  revision: number
  counts: Record<string, number>
  primitives: Primitive[]
}

export interface GpuReport {
  cuda_available: boolean
  devices: Array<Record<string, unknown>>
  torch: string | null
  backends: string[]
  provider: string
  notes: string[]
  ollama: { available: boolean; url: string; models: string[] }
}

export interface SearchResult {
  kind: 'entity' | 'relationship' | 'message'
  id: string
  name: string
  type?: string
  score: number
  snippet: string
}

// --------------------------------------------------------------------------- //
// Phase 2 read-only API payloads (P2.4–P2.6, P2.8, Enhancements B/C)
// --------------------------------------------------------------------------- //
export interface EventsResponse {
  ok: boolean
  events: EventRecord[]
  count: number
  read_only: boolean
}

export interface ReplayResponse {
  ok: boolean
  events: EventRecord[]
  count: number
  current_revision: number
  read_only: boolean
}

export interface ObservationsResponse {
  ok: boolean
  observations: ObservationRecord[]
  count: number
  read_only: boolean
}

export interface MessagesResponse {
  ok: boolean
  messages: MessageRecord[]
  count: number
  read_only: boolean
}

export interface BindingsResponse {
  ok: boolean
  bindings: BindingRecord[]
  count: number
  read_only: boolean
}

export interface RulesResponse {
  ok: boolean
  rules: RuleRecord[]
  count: number
  read_only: boolean
}

/** Enhancement B — index of revisions present in the event log. */
export interface HistoryIndex {
  ok: boolean
  current_revision: number
  read_only: boolean
  revisions: Array<{
    revision: number
    events: number
    kinds: Record<string, number>
    started_at: string | null
    ended_at: string | null
  }>
  max_revision: number
}

/** Enhancement B — the universe derived at a past revision (read-only). */
export interface DerivedHistory {
  ok: boolean
  revision: number
  current_revision: number
  derived: boolean
  read_only: boolean
  events_folded: number
  entities: Entity[]
  relationships: Relationship[]
}

/** Enhancement C — behavioral profile of one Agent identity. */
export interface AgentProfile {
  entity: Entity
  memory: AgentMemoryRecord[]
  memory_count: number
  messages_sent: number
  messages_received: number
  observations_recorded: number
  bindings: BindingRecord[]
  relationships: Relationship[]
}

export interface AgentsResponse {
  ok: boolean
  agents: AgentProfile[]
  count: number
  read_only: boolean
}

/** Phase 2.1 — Universal Semantic Ingestion report. */
export interface IngestReport {
  ok: boolean
  format: string
  dry_run: boolean
  canonical: { entities: number; relationships: number }
  entities: Array<{ id: string; name: string; type: string; state: string }>
  relationships: Array<{ type: string; source: string; target: string }>
  unresolved_references: Array<{ source: string; type: string; target: string }>
  created?: { entities: number; relationships: number }
  skipped?: Array<{ kind: string; id?: string; name?: string; type?: string }>
  conflicts?: Array<{ kind: string; id: string; name: string; note: string }>
  automation?: Array<Record<string, unknown>>
  revision?: number
  error?: string
}

export const INGEST_FORMATS = [
  'auto',
  'json',
  'ndjson',
  'yaml',
  'toml',
  'xml',
  'csv',
  'markdown',
  'text',
  'sql',
] as const

export type IngestFormat = (typeof INGEST_FORMATS)[number]

export type ConnectionStatus = 'connecting' | 'remote' | 'local-mirror' | 'offline'

/** The IRP phase order. Identity first, always. */
export const RECONSTRUCTION_PHASES = [
  'identity',
  'relationships',
  'knowledge',
  'manifestation',
  'validated',
] as const

export type ReconstructionPhaseName = (typeof RECONSTRUCTION_PHASES)[number]
