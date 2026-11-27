import { store } from './store'
import { newId } from './ids'
import type { Operation } from './types'

/**
 * Behavior Engine — Phase 2 (P2.3–P2.8).
 *
 * Deterministic semantic operations for the behavioral layer: agent memory,
 * communication, observations, infrastructure bindings and semantic
 * automation rules. Every function compiles to the same op contract as the
 * Genesis engines; the store echoes locally and reconciles canonically.
 */

// ---------------------------------------------------------------- P2.3 memory

export function addAgentMemory(
  agentId: string,
  content: string,
  kind = 'note',
  metadata: Record<string, unknown> = {},
): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'add_agent_memory',
    payload: { agent_id: agentId, content, kind, metadata },
  }
  void store.dispatch([op])
}

// ---------------------------------------------------------------- P2.6 comms

export function sendMessage(input: {
  from: string
  to: string
  body: string
  subject?: string
  threadId?: string
  metadata?: Record<string, unknown>
}): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'send_message',
    payload: {
      from: input.from,
      to: input.to,
      body: input.body,
      subject: input.subject ?? null,
      thread_id: input.threadId ?? null,
      metadata: input.metadata ?? {},
    },
  }
  void store.dispatch([op])
}

// -------------------------------------------------------------- P2.5 observe

export function recordObservation(
  observerId: string,
  observedId: string,
  note?: string,
  data: Record<string, unknown> = {},
): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'record_observation',
    payload: { observer_id: observerId, observed_id: observedId, note: note ?? null, data },
  }
  void store.dispatch([op])
}

// ---------------------------------------------------------------- P2.7 bind

export function createBinding(input: {
  entityId: string
  kind: string
  identifier: string
  state?: string
  metadata?: Record<string, unknown>
  id?: string
}): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'create_binding',
    payload: {
      id: input.id ?? undefined,
      entity_id: input.entityId,
      kind: input.kind,
      identifier: input.identifier,
      state: input.state ?? 'Active',
      metadata: input.metadata ?? {},
    },
  }
  void store.dispatch([op])
}

export function deleteBinding(bindingId: string): void {
  const op: Operation = { id: newId('op'), kind: 'delete_binding', payload: { id: bindingId } }
  void store.dispatch([op])
}

// ---------------------------------------------------------------- P2.8 rules

export function createRule(input: {
  id?: string
  name: string
  trigger: { kind: 'on_event' | 'state_is'; event?: string; state?: string; subject_type?: string }
  actions: Array<{ kind: string; [key: string]: unknown }>
  enabled?: boolean
}): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'create_rule',
    payload: {
      id: input.id ?? undefined,
      name: input.name,
      trigger: input.trigger,
      actions: input.actions,
      enabled: input.enabled ?? true,
    },
  }
  void store.dispatch([op])
}

export function updateRule(
  ruleId: string,
  patch: { name?: string; enabled?: boolean; trigger?: Record<string, unknown>; actions?: Array<Record<string, unknown>> },
): void {
  const op: Operation = { id: newId('op'), kind: 'update_rule', payload: { id: ruleId, patch } }
  void store.dispatch([op])
}

export function deleteRule(ruleId: string): void {
  const op: Operation = { id: newId('op'), kind: 'delete_rule', payload: { id: ruleId } }
  void store.dispatch([op])
}

/** Force a deterministic automation pass (condition rules evaluated now). */
export function evaluateRules(ruleIds?: string[]): void {
  const op: Operation = {
    id: newId('op'),
    kind: 'evaluate_rules',
    payload: ruleIds ? { rule_ids: ruleIds } : {},
  }
  void store.dispatch([op])
}
