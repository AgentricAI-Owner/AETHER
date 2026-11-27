import type { CreateEntityInput } from './entityEngine'
import { DEFAULT_RELATIONSHIP_TYPES } from './primitives'
import { store } from './store'

/**
 * CommandParser — conversational input compiled into deterministic semantic
 * operations.
 *
 * Nothing in AETHER happens because a sentence "sounds right": every phrase
 * is parsed into an explicit intent, and the intent is executed by the same
 * engines that direct manipulation uses. Conversation and clicking are two
 * front-ends for identical physics.
 */

export type Intent =
  | { kind: 'create_entity'; input: CreateEntityInput }
  | { kind: 'create_relationship'; type: string; source: string; target: string }
  | { kind: 'delete_entity'; ref: string }
  | { kind: 'delete_relationship'; source: string; target: string; type?: string }
  | { kind: 'rename'; ref: string; name: string }
  | { kind: 'set_state'; ref: string; state: string; subjectType: 'entity' | 'relationship' }
  | { kind: 'show_state'; ref: string }
  | { kind: 'inspect'; ref: string }
  | { kind: 'show_relationships'; ref?: string }
  | { kind: 'lineage'; ref: string }
  | { kind: 'evolve'; ref: string; patch: Record<string, unknown>; note?: string }
  | { kind: 'group'; refs: string[]; name?: string }
  | { kind: 'search'; query: string }
  | { kind: 'reconstruct' }
  | { kind: 'export' }
  | { kind: 'import' }
  | { kind: 'help' }
  | { kind: 'unknown'; message: string }

const VERB_TO_TYPE: Record<string, string> = {
  depend: 'Depends_On',
  depends: 'Depends_On',
  dependent: 'Depends_On',
  require: 'Depends_On',
  requires: 'Depends_On',
  host: 'Hosts',
  hosts: 'Hosts',
  contain: 'Contains',
  contains: 'Contains',
  include: 'Contains',
  use: 'Uses',
  uses: 'Uses',
  own: 'Owns',
  owns: 'Owns',
  report: 'Reports_To',
  reports: 'Reports_To',
  create: 'Creates',
  creates: 'Creates',
  observe: 'Observes',
  observes: 'Observes',
  watch: 'Observes',
  extend: 'Extends',
  extends: 'Extends',
  communicate: 'Communicates_With',
  communicates: 'Communicates_With',
  connect: 'Connected_To',
  connected: 'Connected_To',
}

function titleCase(s: string): string {
  return s
    .split(/\s+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

function stripQuotes(s: string): string {
  return s.replace(/^["']|["']$/g, '').trim()
}

function normalize(raw: string): string {
  return raw
    .replace(/[!?]+$/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

/** Find a configured relationship type that best matches a phrase. */
function matchRelationshipType(phrase: string): string | null {
  const p = phrase.toLowerCase()
  for (const t of DEFAULT_RELATIONSHIP_TYPES) {
    if (p.includes(t.toLowerCase().replace(/_/g, ' ')) || p.includes(t.toLowerCase())) return t
  }
  const lastWord = p.split(/\s+/).pop() ?? ''
  if (VERB_TO_TYPE[lastWord]) return VERB_TO_TYPE[lastWord]
  return null
}

export function parseCommand(raw: string): Intent {
  const text = normalize(raw)
  if (!text) return { kind: 'unknown', message: 'Empty command.' }
  const lower = text.toLowerCase()

  // ------------------------------------------------------------ help / meta
  if (/^(help|\?|commands|\/help)$/i.test(text)) return { kind: 'help' }
  if (/^(reconstruct|run reconstruction|restore universe|identity reconstruction)/i.test(lower))
    return { kind: 'reconstruct' }
  if (/^(export|export universe|dump universe)/i.test(lower)) return { kind: 'export' }
  if (/^(import|import universe|load universe)/i.test(lower)) return { kind: 'import' }

  // ------------------------------------------------------------- searching
  const searchMatch = text.match(/^(?:search|find|query|locate)\s+(?:entity\s+)?["']?(.+?)["']?$/i)
  if (searchMatch) return { kind: 'search', query: searchMatch[1].trim() }

  // ---------------------------------------------------------------- create
  const createMatch = text.match(/^create\s+(.+)$/i)
  if (createMatch) {
    const rest = createMatch[1].trim()

    // "Create Entity Alpha" / "Create an Entity named Alpha"
    const asEntity = rest.match(/^(?:an?\s+)?entity\s+(?:named\s+)?(.+)$/i)
    const phrase = asEntity ? asEntity[1] : rest

    const relationMatch = phrase.match(
      /^(?:a\s+)?(relationship|link|edge|connection)\s+(?:from\s+)?(.+?)\s+(?:->|→|to|and)\s+(.+)$/i,
    )
    if (relationMatch) {
      return {
        kind: 'create_relationship',
        type: 'Connected_To',
        source: relationMatch[2].trim(),
        target: relationMatch[3].trim(),
      }
    }

    // "Create Server Node Alpha" → type from first known type token
    const tokens = phrase.split(/\s+/).filter(Boolean)
    const types = [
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
    ]
    let type = 'Node'
    let name = phrase
    const first = tokens[0]?.toLowerCase() ?? ''
    const typeIndex = types.findIndex((t) => t.toLowerCase() === first)
    if (typeIndex >= 0) {
      type = types[typeIndex]
      name = tokens.length > 1 ? tokens.slice(1).join(' ') : types[typeIndex]
      if (tokens.length === 1) name = types[typeIndex]
    } else {
      name = titleCase(phrase)
    }

    // "Create Database Payments for ledger work"
    const purposeMatch = text.match(/\s+(?:for|because|to|purpose[:=])\s+(.+)$/i)
    const purpose = purposeMatch ? stripQuotes(purposeMatch[1]) : ''

    return {
      kind: 'create_entity',
      input: { name: stripQuotes(name) || titleCase(phrase), type, purpose },
    }
  }

  // --------------------------------------------------------------- connect
  const connectMatch = text.match(
    /^(?:connect|link|relate|make|map)\s+(.+?)\s+(?:->|→|to|with|into|as)\s+(.+)$/i,
  )
  if (connectMatch) {
    let source = connectMatch[1].trim()
    let target = connectMatch[2].trim()
    let type = 'Connected_To'

    // "Connect Alpha to Beta as Depends_On" / "via Depends_On"
    const typed = target.match(/^(.+?)\s+(?:as|via|using|with type)\s+(\w+)$/i)
    if (typed) {
      target = typed[1].trim()
      const t = typed[2].trim()
      const known = DEFAULT_RELATIONSHIP_TYPES.find(
        (k) => k.toLowerCase() === t.toLowerCase(),
      )
      type = known ?? t.replace(/\s+/g, '_')
    } else {
      const verbType = matchRelationshipType(source)
      if (verbType && /^(?:make|map)\b/i.test(text)) type = verbType
      const pre = target.match(/^(?:a\s+)?(\w+)\s+(?:of|from)\s+(.+)$/i)
      if (pre && VERB_TO_TYPE[pre[1].toLowerCase()]) {
        type = VERB_TO_TYPE[pre[1].toLowerCase()]
        target = pre[2]
      }
    }

    source = source.replace(/^(?:entity\s+)/i, '')
    target = target.replace(/\s+(?:entity|that|which)$/i, '')
    return { kind: 'create_relationship', type, source, target }
  }

  // verb-phrased relationship: "Alpha depends on Beta"
  const verbPhrase = text.match(/^(.+?)\s+(depend(?:s|ing)? on|relies on|hosts?|contains?|uses?|owns?|reports? to|creates?|observes?|extends?|communicates? with)\s+(.+)$/i)
  if (verbPhrase) {
    const verb = verbPhrase[2].toLowerCase().replace(/\s+on$|s$/, '')
    const key = Object.keys(VERB_TO_TYPE).find((k) => verb.startsWith(k.slice(0, 5)))
    return {
      kind: 'create_relationship',
      type: key ? VERB_TO_TYPE[key] : 'Connected_To',
      source: verbPhrase[1].trim(),
      target: verbPhrase[3].trim(),
    }
  }

  // ------------------------------------------------------------- disconnect
  const disconnect = text.match(/^(?:delete\s+)?(?:the\s+)?(?:relationship|link|edge)\s+(.+?)\s+(?:->|→|to|from)\s+(.+)$/i)
  if (disconnect) {
    return {
      kind: 'delete_relationship',
      source: disconnect[1].trim(),
      target: disconnect[2].trim(),
    }
  }
  const disconnectAlt = text.match(/^disconnect\s+(.+?)\s+from\s+(.+)$/i)
  if (disconnectAlt) {
    return { kind: 'delete_relationship', source: disconnectAlt[1], target: disconnectAlt[2] }
  }

  // ---------------------------------------------------------------- rename
  const rename = text.match(/^rename\s+(?:entity\s+)?["']?(.+?)["']?\s+(?:to|as|into)\s+["']?(.+?)["']?$/i)
  if (rename) return { kind: 'rename', ref: rename[1], name: rename[2] }

  // ---------------------------------------------------------------- group
  // Must be tested before the set-state rule: "Group Alpha, Beta as Cluster"
  // otherwise parses as "set state of 'Group Alpha, Beta' to 'Cluster'".
  const group = text.match(/^group\s+(.+?)(?:\s+as\s+(.+))?$/i)
  if (group) {
    const refs = group[1]
      .split(/\s*,\s*|\s+and\s+|\s*\+\s*/)
      .map((s) => s.trim())
      .filter(Boolean)
    return { kind: 'group', refs, name: group[2]?.trim() }
  }

  // ------------------------------------------------------------- set state
  const setState = text.match(
    /^(?:set\s+)?(?:state\s+(?:of\s+)?)?(?:entity\s+)?["']?(.+?)["']?\s+(?:state\s+)?(?:to|as|=|:)\s*(?:state\s+)?["']?([a-z][\w ]*)["']?$/i,
  )
  const markState = text.match(/^mark\s+(?:entity\s+)?["']?(.+?)["']?\s+(?:as|to)\s+([a-z][\w ]*)$/i)
  const stateTo = setState ?? markState
  if (stateTo) {
    const ref = stateTo[1].trim()
    const stateRaw = stateTo[2].trim()
    const canonical =
      store.config.states.find((s) => s.toLowerCase() === stateRaw.toLowerCase()) ??
      titleCase(stateRaw)
    const rel = /^relationship\s+/i.test(ref) || storeIsRelationshipRef(ref)
    return {
      kind: 'set_state',
      ref: rel ? ref.replace(/^relationship\s+/i, '') : ref,
      state: canonical,
      subjectType: rel ? 'relationship' : 'entity',
    }
  }

  // --------------------------------------------------------- show commands
  const showRel = text.match(/^show\s+(?:all\s+)?relationships(?:\s+(?:of|for|from|to|belonging to)\s+(.+))?$/i)
  if (showRel) return { kind: 'show_relationships', ref: showRel[1]?.trim() }

  const showState = text.match(/^show\s+(?:the\s+)?state\s+(?:of\s+)?(?:entity\s+)?["']?(.+?)["']?$/i)
  if (showState) return { kind: 'show_state', ref: showState[1] }

  const lineage = text.match(/^(?:display|show)\s+(?:the\s+)?lineage\s+(?:of\s+)?(?:entity\s+)?["']?(.+?)["']?$/i)
  if (lineage) return { kind: 'lineage', ref: lineage[1] }

  const inspect = text.match(/^(?:inspect|select|detail|details|open|info|about)\s+(?:entity\s+)?["']?(.+?)["']?$/i)
  if (inspect) return { kind: 'inspect', ref: inspect[1] }

  // --------------------------------------------------------------- evolve
  const evolve = text.match(/^evolve\s+(?:entity\s+)?["']?(.+?)["']?\s*[:=]?\s*(.+)$/i)
  if (evolve) {
    const ref = evolve[1].trim()
    const assignments = evolve[2].trim()
    const patch: Record<string, unknown> = {}
    for (const part of assignments.split(/\s*,\s*|\s*\+\s+/)) {
      const m = part.match(/^(\w+)\s*[:=]\s*(.+)$/)
      if (!m) continue
      const key = m[1].toLowerCase()
      const value = stripQuotes(m[2])
      if (key === 'name' || key === 'type' || key === 'purpose') patch[key] = value
      else if (key === 'roles' || key === 'capabilities')
        patch[key] = value.split(/\s*[|/]\s*|\s*,\s*/).filter(Boolean)
      else patch.metadata = { ...(patch.metadata as object), [key]: value }
    }
    return { kind: 'evolve', ref, patch, note: assignments }
  }

  // --------------------------------------------------------------- delete
  const del = text.match(/^delete\s+(?:the\s+)?(?:entity\s+)?["']?(.+?)["']?$/i)
  if (del) return { kind: 'delete_entity', ref: del[1] }
  const delRel = text.match(/^remove\s+(?:the\s+)?link\s+(.+?)\s+from\s+(.+)$/i)
  if (delRel) return { kind: 'delete_relationship', source: delRel[1], target: delRel[2] }

  return {
    kind: 'unknown',
    message: `Unrecognized command: "${text}". Try: Create Entity Alpha · Connect Alpha To Beta · Set State Alpha to Learning · Inspect Alpha · Display Lineage Alpha · Help`,
  }
}

/** Relationship references may be prefixed with "relationship". */
function storeIsRelationshipRef(ref: string): boolean {
  return /^relationship\b/i.test(ref)
}

export const COMMAND_EXAMPLES = [
  'Create Entity Alpha',
  'Create Server Node Gateway',
  'Connect Alpha To Beta as Depends_On',
  'Set State Beta to Learning',
  'Rename Entity Alpha to Alpha Prime',
  'Inspect Entity Alpha',
  'Show Relationships',
  'Display Lineage Alpha',
  'Evolve Alpha type=Server, roles=ingress',
  'Group Alpha, Beta as Cluster',
  'Search knowledge',
  'Reconstruct',
  'Help',
]
