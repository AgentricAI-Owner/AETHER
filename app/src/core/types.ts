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
  /**
   * Subjects removed by the batch. The server reports deletions separately so
   * a canonical merge can drop them instead of re-adding the dead rows.
   */
  deleted?: { kind: 'entity' | 'relationship'; id: string }[]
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
  kind: 'entity' | 'relationship'
  id: string
  name: string
  type?: string
  score: number
  snippet: string
}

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
