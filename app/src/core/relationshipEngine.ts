import { store } from './store'
import { newId } from './ids'
import type { Operation, Relationship } from './types'
import { DEFAULT_RELATIONSHIP_TYPES } from './primitives'

/**
 * Relationship Engine — relationships are first-class semantic objects.
 *
 * A relationship is never stored as metadata hanging off an entity: it owns
 * an identity, a state, health, metadata, creation history and (in later
 * phases) behaviour. Deleting an entity's metadata never deletes a
 * relationship; relationships are created, inspected and destroyed on
 * their own terms.
 */

export interface CreateRelationshipInput {
  type: string
  source: string
  target: string
  state?: string
  health?: number
  metadata?: Record<string, unknown>
}

export function isValidRelationshipType(type: string): boolean {
  const configured = store.config.relationship_types
  if (configured.length) return configured.includes(type)
  return (DEFAULT_RELATIONSHIP_TYPES as readonly string[]).includes(type)
}

export function createRelationship(input: CreateRelationshipInput): Relationship | null {
  const source = store.resolve(input.source)
  const target = store.resolve(input.target)
  if (!source || !target) return null
  if (source.id === target.id) return null
  // Mirror the server's uniqueness rule (type + source + target) locally, so a
  // duplicate is reported instead of dispatched and echoed into the store.
  const duplicate = [...store.relationships.values()].find(
    (r) => r.type === input.type && r.source === source.id && r.target === target.id,
  )
  if (duplicate) return null

  const id = newId('rel')
  const op: Operation = {
    id: newId('op'),
    kind: 'create_relationship',
    payload: {
      id,
      type: input.type,
      source: source.id,
      target: target.id,
      state: input.state ?? 'Active',
      health: input.health ?? 1,
      metadata: input.metadata ?? {},
    },
  }
  void store.dispatch([op])
  return store.relationships.get(id) ?? null
}

export function updateRelationship(
  id: string,
  patch: { type?: string; state?: string; health?: number; metadata?: Record<string, unknown> },
): void {
  void store.dispatch([{ id: newId('op'), kind: 'update_relationship', payload: { id, patch } }])
}

export function deleteRelationship(id: string): void {
  void store.dispatch([{ id: newId('op'), kind: 'delete_relationship', payload: { id } }])
}

/** Relationship graph traversal — one hop. */
export function neighbors(id: string, type?: string): Array<{ entity: string; relationship: Relationship }> {
  const out: Array<{ entity: string; relationship: Relationship }> = []
  for (const rel of store.relationshipsOf(id)) {
    if (type && rel.type !== type) continue
    const other = rel.source === id ? rel.target : rel.source
    out.push({ entity: other, relationship: rel })
  }
  return out
}

/** Breadth-first semantic traversal, bounded for safety. */
export function traverse(id: string, maxDepth = 3, type?: string): Map<string, number> {
  const depth = new Map<string, number>([[id, 0]])
  const queue = [id]
  while (queue.length) {
    const cur = queue.shift()!
    const d = depth.get(cur)!
    if (d >= maxDepth) continue
    for (const { entity } of neighbors(cur, type)) {
      if (!depth.has(entity)) {
        depth.set(entity, d + 1)
        queue.push(entity)
      }
    }
  }
  return depth
}

/** Health aggregation used by state visualisation. */
export function relationshipHealth(entityId: string): number {
  const rels = store.relationshipsOf(entityId)
  if (!rels.length) return 1
  return rels.reduce((acc, r) => acc + (r.health ?? 1), 0) / rels.length
}
