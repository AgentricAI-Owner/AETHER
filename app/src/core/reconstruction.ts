import { store } from './store'
import type { Entity, ReconstructReport } from './types'
import { RECONSTRUCTION_PHASES } from './types'

/**
 * Identity Reconstruction Protocol (client side).
 *
 * The protocol assumes manifestations are replaceable while entities
 * persist. Recovery order is fixed and non-negotiable:
 *
 *   1. identity        — names, roles, classifications, purposes, lineage
 *   2. relationships   — the semantic graph between recovered identities
 *   3. knowledge       — metadata, roles, capabilities, embeddings
 *   4. manifestation   — rebuild visual representation
 *   5. validated       — prove identity continuity
 */

export interface ContinuityIssue {
  entity_id: string
  name: string
  issue: string
}

export interface IdentityReport {
  entity: Entity
  names: string[]
  roles: string[]
  classifications: string[]
  purposes: string[]
  lineage: string[]
}

/** Phase 1 data: what makes an entity itself. */
export function identityReport(entity: Entity): IdentityReport {
  const roles = Array.isArray(entity.metadata?.roles) ? (entity.metadata.roles as string[]) : []
  const lineage = [
    `origin: ${entity.lineage.origin}`,
    `generation: ${entity.lineage.generation}`,
    `created: ${entity.created_at}`,
    ...entity.lineage.ancestry.map((a) => `ancestry: ${a}`),
  ]
  return {
    entity,
    names: [entity.name],
    roles,
    classifications: [entity.type, ...(Array.isArray(entity.metadata?.classifications) ? (entity.metadata.classifications as string[]) : [])],
    purposes: entity.lineage.purpose_history.length ? entity.lineage.purpose_history : [entity.purpose],
    lineage,
  }
}

/** Phase 2 data: relationships attached to a recovered identity. */
export function relationshipReport(entity: Entity) {
  return store.relationshipsOf(entity.id).map((r) => ({
    relationship: r,
    other: store.entity(r.source === entity.id ? r.target : r.source),
    direction: r.source === entity.id ? 'outgoing' : 'incoming',
  }))
}

/** Phase 5: local identity continuity verification (works offline). */
export function verifyContinuity(): { ok: boolean; issues: ContinuityIssue[]; verified: number } {
  const issues: ContinuityIssue[] = []
  let verified = 0
  for (const e of store.entities.values()) {
    const local: string[] = []
    if (!e.id) local.push('missing id')
    if (!e.name) local.push('missing name')
    if (!e.purpose && e.lineage.purpose_history.length === 0) local.push('missing purpose')
    if (!e.lineage) local.push('missing lineage')
    if (typeof e.lineage?.generation !== 'number') local.push('missing generation counter')
    if (!e.representation || typeof e.representation.x !== 'number') local.push('missing manifestation')
    for (const r of store.relationshipsOf(e.id)) {
      if (!store.entity(r.source) || !store.entity(r.target)) {
        local.push(`relationship ${r.id} has a dangling endpoint`)
      }
    }
    if (local.length) issues.push({ entity_id: e.id, name: e.name, issue: local.join('; ') })
    else verified++
  }
  return { ok: issues.length === 0, issues, verified }
}

/**
 * Execute the full protocol. Delegates to the embedded store when it is
 * reachable; otherwise performs a local continuity verification so identity
 * can still be proven while offline.
 */
export async function runReconstruction(): Promise<ReconstructReport> {
  const remote = await store.reconstruct()
  if (remote) return remote

  const continuity = verifyContinuity()
  return {
    ok: continuity.ok,
    identity_continuity: continuity.ok,
    summary: continuity.ok
      ? `Local reconstruction verified ${continuity.verified} identities (offline mirror).`
      : `Local reconstruction found ${continuity.issues.length} continuity issues.`,
    phases: RECONSTRUCTION_PHASES.map((phase) => ({
      phase,
      ok: phase === 'validated' ? continuity.ok : true,
      recovered:
        phase === 'identity'
          ? store.entities.size
          : phase === 'relationships'
            ? store.relationships.size
            : phase === 'knowledge'
              ? [...store.entities.values()].filter((e) => Object.keys(e.metadata ?? {}).length > 0).length
              : phase === 'manifestation'
                ? [...store.entities.values()].filter((e) => e.representation).length
                : continuity.verified,
      issues:
        phase === 'validated'
          ? continuity.issues.map((i) => `${i.name || i.entity_id}: ${i.issue}`)
          : [],
    })),
  }
}
