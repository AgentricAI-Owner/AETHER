import { store } from './store'
import { newId } from './ids'
import type { EvolutionRecord, Operation } from './types'

/**
 * Evolution Engine — adaptation without replacement.
 *
 * Evolution may modify properties, relationships, roles, capabilities and
 * representation, but it NEVER implies replacement of the underlying entity:
 * the id is immutable, the generation counter increments, and every change
 * is recorded so continuity of identity can be proven later.
 */

export interface EvolutionPatch {
  name?: string
  type?: string
  purpose?: string
  metadata?: Record<string, unknown>
  roles?: string[]
  capabilities?: string[]
}

export function evolveEntity(id: string, patch: EvolutionPatch, note?: string): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'evolve_entity',
    payload: { id, patch, note: note ?? null },
  }
  void store.dispatch([op])
}

/** Evolve roles — identity preserved, generation incremented. */
export function setRoles(id: string, roles: string[], note?: string): void {
  evolveEntity(id, { roles }, note ?? 'roles evolved')
}

export function setCapabilities(id: string, capabilities: string[], note?: string): void {
  evolveEntity(id, { capabilities }, note ?? 'capabilities evolved')
}

/** Refine purpose: identity continues, purpose history grows. */
export function refinePurpose(id: string, purpose: string): void {
  evolveEntity(id, { purpose }, 'purpose refined')
}

/** Evolution timeline for an entity, newest first. */
export function evolutionTimeline(id: string): EvolutionRecord[] {
  return store.evolutionsOf(id).slice().reverse()
}

/** True when the entity has evolved while keeping the same identity. */
export function identityContinuityPreserved(id: string): boolean {
  const e = store.entity(id)
  if (!e) return false
  const generations = store.evolutionsOf(id)
  return e.lineage.generation === generations.length
}

/**
 * Evolution of relationships: type/metadata changes are recorded as
 * relationship updates and surfaced as state transitions.
 */
export function evolveRelationship(
  id: string,
  patch: { type?: string; metadata?: Record<string, unknown>; health?: number },
): void {
  void store.dispatch([{ id: newId('op'), kind: 'update_relationship', payload: { id, patch } }])
}
