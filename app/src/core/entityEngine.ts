import { store } from './store'
import { newId, nowIso } from './ids'
import { spiralPosition } from '../layout/layout'
import type { Entity, Operation } from './types'

/**
 * Entity Engine — the Identity primitive made executable.
 *
 * Every entity in the universe (servers, agents, humans, databases,
 * workflows, organisations, knowledge, infrastructure) inherits from this
 * single definition. Identity is assigned once and never changes; name,
 * type, purpose, roles and capabilities may evolve without replacement.
 */

export interface CreateEntityInput {
  name: string
  type?: string
  purpose?: string
  state?: string
  metadata?: Record<string, unknown>
  x?: number
  y?: number
  size?: number
  shape?: string
  color?: string | null
  origin?: 'genesis' | 'user' | 'reconstruction'
}

export function createEntity(input: CreateEntityInput): Entity {
  const id = newId('ent')
  const pos =
    input.x !== undefined && input.y !== undefined
      ? { x: input.x, y: input.y }
      : spiralPosition(store.entities.size)

  const op: Operation = {
    id: newId('op'),
    kind: 'create_entity',
    payload: {
      id,
      name: input.name,
      type: input.type ?? 'Node',
      purpose: input.purpose ?? '',
      state: input.state ?? 'Active',
      metadata: input.metadata ?? {},
      x: Math.round(pos.x),
      y: Math.round(pos.y),
      size: input.size ?? 1,
      shape: input.shape ?? 'orb',
      color: input.color ?? null,
      origin: input.origin ?? 'user',
    },
  }
  void store.dispatch([op])
  return store.entity(id)! // echoed synchronously by the store
}

/** Create several entities at once (bulk authoring / seeding). */
export function createEntities(inputs: CreateEntityInput[]): Entity[] {
  const ops: Operation[] = inputs.map((input) => ({
    id: newId('op'),
    kind: 'create_entity' as const,
    payload: {
      ...input,
      id: newId('ent'),
      x: input.x ?? spiralPosition(store.entities.size + inputs.indexOf(input)).x,
      y: input.y ?? spiralPosition(store.entities.size + inputs.indexOf(input)).y,
    },
  }))
  void store.dispatch(ops)
  return ops.map((op) => store.entity(op.payload.id as string)).filter(Boolean) as Entity[]
}

export function renameEntity(id: string, name: string): void {
  void store.dispatch([
    { id: newId('op'), kind: 'update_entity', payload: { id, patch: { name } } },
  ])
}

export function editEntity(
  id: string,
  patch: { name?: string; type?: string; purpose?: string; metadata?: Record<string, unknown> },
): void {
  void store.dispatch([{ id: newId('op'), kind: 'update_entity', payload: { id, patch } }])
}

export function moveEntity(id: string, x: number, y: number): void {
  void store.dispatch([{ id: newId('op'), kind: 'move_entity', payload: { id, x, y } }])
}

export function deleteEntity(id: string): void {
  void store.dispatch([{ id: newId('op'), kind: 'delete_entity', payload: { id, cascade: true } }])
}

/** Display lineage: identity continuity across the entity's whole life. */
export function displayLineage(id: string) {
  const entity = store.entity(id)
  if (!entity) return null
  return {
    entity,
    generations: entity.lineage.generation,
    origin: entity.lineage.origin,
    purposeHistory: entity.lineage.purpose_history,
    events: store.lineageOf(id),
    evolutions: store.evolutionsOf(id),
    states: store.statesOf(id),
  }
}

/** Roles and capabilities live in metadata but are surfaced as identity. */
export function rolesOf(entity: Entity): string[] {
  const r = entity.metadata?.roles
  return Array.isArray(r) ? (r as string[]) : []
}

export function capabilitiesOf(entity: Entity): string[] {
  const c = entity.metadata?.capabilities
  return Array.isArray(c) ? (c as string[]) : []
}

export function createdAtLabel(entity: Entity): string {
  try {
    return new Date(entity.created_at).toLocaleString()
  } catch {
    return entity.created_at || nowIso()
  }
}
