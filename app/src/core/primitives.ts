import type { UniverseConfig } from './types'

/**
 * Genesis defaults for the five-primitive universe.
 * All values are overridable through `config/aether.json` served by the backend.
 */

export const DEFAULT_RELATIONSHIP_TYPES = [
  'Connected_To',
  'Depends_On',
  'Communicates_With',
  'Hosts',
  'Contains',
  'Uses',
  'Owns',
  'Reports_To',
  'Creates',
  'Observes',
  'Extends',
] as const

export const DEFAULT_STATES = [
  'Active',
  'Inactive',
  'Learning',
  'Rebuilding',
  'Healthy',
  'Failed',
  'Corrupted',
  'Evolving',
  'Unknown',
] as const

export const DEFAULT_STATE_COLORS: Record<string, string> = {
  Active: '#22c55e',
  Inactive: '#64748b',
  Learning: '#38bdf8',
  Rebuilding: '#f59e0b',
  Healthy: '#10b981',
  Failed: '#ef4444',
  Corrupted: '#a855f7',
  Evolving: '#f97316',
  Unknown: '#94a3b8',
}

export const DEFAULT_RELATIONSHIP_COLORS: Record<string, string> = {
  Connected_To: '#38bdf8',
  Depends_On: '#f59e0b',
  Communicates_With: '#22d3ee',
  Hosts: '#a78bfa',
  Contains: '#64748b',
  Uses: '#34d399',
  Owns: '#f472b6',
  Reports_To: '#fbbf24',
  Creates: '#4ade80',
  Observes: '#94a3b8',
  Extends: '#fb923c',
}

export const DEFAULT_ENTITY_TYPES = [
  'Node',
  'Server',
  'Database',
  'Agent',
  'Human',
  'Workflow',
  'Organization',
  'Service',
  'Knowledge',
  'Infrastructure',
] as const

export const DEFAULT_CONFIG: UniverseConfig = {
  primitives: ['Identity', 'Relationship', 'State', 'Evolution', 'Persistence'],
  relationship_types: [...DEFAULT_RELATIONSHIP_TYPES],
  states: [...DEFAULT_STATES],
  state_colors: { ...DEFAULT_STATE_COLORS },
  relationship_colors: { ...DEFAULT_RELATIONSHIP_COLORS },
  default_entity_types: [...DEFAULT_ENTITY_TYPES],
}

/** Semantic shape families — manifestations only, identity is unaffected. */
export const SHAPES = ['orb', 'node', 'cube', 'prism', 'ring', 'core'] as const
export type Shape = (typeof SHAPES)[number]

/** Resolve a state to its visual indicator colour (configurable). */
export function stateColor(config: UniverseConfig, state: string): string {
  return config.state_colors[state] ?? '#64748b'
}

export function relationshipColor(config: UniverseConfig, type: string): string {
  return config.relationship_colors[type] ?? '#475569'
}

/** Whether a state string is a known primitive state or a custom one. */
export function isCustomState(config: UniverseConfig, state: string): boolean {
  return !config.states.includes(state)
}
