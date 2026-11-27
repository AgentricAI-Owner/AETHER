import { store } from './store'
import { newId } from './ids'
import type { Operation, StateRecord } from './types'
import { stateColor } from './primitives'

/**
 * State Engine — State represents current reality.
 *
 * Every transition is recorded historically and every state change has a
 * configurable visual indicator in the workspace. Custom states are allowed;
 * they simply inherit the default indicator until configured.
 */

export type StateSubjectType = 'entity' | 'relationship'

export function setState(
  subjectType: StateSubjectType,
  subjectId: string,
  state: string,
  reason?: string,
): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'set_state',
    payload: { subject_type: subjectType, subject_id: subjectId, state, reason: reason ?? null },
  }
  void store.dispatch([op])
}

export function setEntityState(id: string, state: string, reason?: string): void {
  setState('entity', id, state, reason)
}

export function setRelationshipState(id: string, state: string, reason?: string): void {
  setState('relationship', id, state, reason)
}

/** History for a subject, newest first. */
export function stateHistory(subjectId: string): StateRecord[] {
  return store.statesOf(subjectId).slice().reverse()
}

/** Visual indicator for a state (colour, pulse behaviour). */
export interface StateIndicator {
  color: string
  pulse: boolean
  glow: number
  label: string
  custom: boolean
}

const PULSE_STATES = new Set(['Learning', 'Evolving', 'Rebuilding', 'Failed', 'Corrupted'])
const GLOW_STATES: Record<string, number> = {
  Failed: 1,
  Corrupted: 0.9,
  Healthy: 0.4,
  Active: 0.3,
  Rebuilding: 0.7,
}

export function stateIndicator(state: string): StateIndicator {
  const color = stateColor(store.config, state)
  const custom = !store.config.states.includes(state)
  return {
    color,
    pulse: PULSE_STATES.has(state),
    glow: GLOW_STATES[state] ?? 0.15,
    label: state,
    custom,
  }
}

/** Transitions available from the configured state vocabulary. */
export function availableStates(): string[] {
  return store.config.states
}
