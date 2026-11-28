# AETHER Phase 2 — Behavioral Relationships

**Branch of authority:** `phase-2-behavioral-relationships`
**Genesis reference:** `v0.1.0-genesis` (frozen — never rewritten)
**Status:** COMPLETE — Phase 2 validated (97/97) and finalized; extended by Phase 2.1 (50/50)
**Maintained continuously.** Every major achievement documented; every architectural decision traceable; every accepted deviation justified.

> Genesis proved: *"A semantic universe can exist."*
> Phase 2 must prove: *"A semantic universe can act"* — without sacrificing
> identity, lineage, continuity, persistence, or reconstruction.

---

## Constitutional constraints (immutable)

Identity may evolve. Identity may not be replaced. Relationships are
first-class entities. Persistence is mandatory. Reconstruction precedes
replacement. Manifestation is not identity. The representation is the system.
Genesis is permanent. Phase 2 extends Genesis; it does not replace it.

---

## Goals

Transition AETHER from a **Static Semantic Universe** to a **Behavioral
Semantic Universe** while maintaining every continuity guarantee established
during Genesis.

## Deliverables checklist (persistent)

| ID | Deliverable | Status | Evidence |
|----|-------------|--------|----------|
| P2.1 | Behavioral relationship framework (lifecycle, state, behavior, lineage, evolution models) | ✅ | `server/engine.py` (`_op_update_relationship` lifecycle model, `_propagate_behavior` D-3, relationship evolutions D-4); phase2_test P2.1 gates (lifecycle proposed→active, evolution rows, propagation, suspended-link isolation) |
| P2.2 | Behavioral relationship types (10 first-class categories) | ✅ | `config/aether.json` + `server/config.py` (20 types = Genesis 11 + 9 behavioral); phase2_test P2.2 gates (superset preserved, all 9 creatable) |
| P2.3 | Agent primitive (identity, memory, state, capabilities, purpose, lineage, reconstruction) | ✅ | `Agent` entity type (D-1), `agent_memory` table, `add_agent_memory` op; phase2_test P2.3 gates (memory persisted, non-Agent rejected) |
| P2.4 | Universe event system (primitive, persistence, replay, reconstruction, lineage) | ✅ | `events` table (D-2), `_emit_event` in every mutation handler, `GET /api/events` + `/api/events/replay`; phase2_test P2.4 gates |
| P2.5 | Observation framework (subscriptions, observer relationships, history, persistence) | ✅ | `record_observation` gated on `Observes` relationship, `observations` table, `GET /api/observations`; phase2_test P2.5 gates (subscription enforcement, survives identity deletion) |
| P2.6 | Agent communication system (message model, persistence, lineage, replay, search) | ✅ | `send_message` (Agent→Agent only), `messages` table, `GET /api/messages`, searchable via `engine.search`; phase2_test P2.6 gates |
| P2.7 | Infrastructure binding foundation (host/service/process/endpoint; bindings are manifestations) | ✅ | `create_binding`/`delete_binding`, `bindings` table, tombstone archive + reconstruction restore (D-6); phase2_test P2.7 gates |
| P2.8 | Semantic automation (rule/trigger/action engines; deterministic, auditable, reconstructable) | ✅ | `server/automation.py` (D-5), `create_rule`/`update_rule`/`delete_rule`/`evaluate_rules`, `AutomationExecuted` events; phase2_test P2.8 gates (id-order, once-per-batch, no recursion, forced pass, atomic rollback) |
| P2.9 | Governance hardening (identity, persistence, reconstruction, behavioral, lineage gates) | ✅ | `scripts/phase2_test.py` 97/97 PASS + `scripts/smoke_test.py` 87/87 PASS (D-8 subset contract) |
| A | Native lineage visualization (identity evolution, relationships, events, reconstruction chains, timeline) | ✅ | `app/src/ui/HistoryPanel.tsx` — event replay timeline with subject focus + lineage phases |
| B | Time navigation (load prior revisions, historical inspection/replay; viewing history never alters history) | ✅ | `derive_history`/`history_index` (D-7), `GET /api/history`, HistoryPanel revision chips + derived read-only view; phase2_test Enh B gates |
| C | Agent profiles (purpose, capabilities, history, lineage, relationships) | ✅ | `GET /api/agents` profile endpoint, Inspector `behavior` tab (memory, traffic, bindings, observations, health); phase2_test Enh C gates |
| D | Semantic health system (Healthy, Degraded, Warning, Failed, Recovering, Reconstructed — influences behavior) | ✅ | `health_states` config, `AgentActivated` announcements on recovery, propagation of health states (D-3), Legend health section; phase2_test Enh D gates |

---

## Architectural decisions (traceable)

### D-1 — Agents are entities, not a parallel identity system

`Agent = Identity + Relationships + State + Behavior + Persistence` is
expressed **as an entity** (type `Agent`) so the Core Five remain the only
identity substrate. Agent-specific persistence (memory) lives in a dedicated
`agent_memory` table keyed by the entity id — never a second identity.
Rationale: a parallel agent table would create two sources of identity truth,
violating "Identity may not be replaced" and the single-store law.

### D-2 — Events are a first-class persisted primitive

Every semantic mutation emits an event row (`events` table) inside the same
transaction as the mutation: atomic, revision-stamped, sequenced. Events carry
the post-mutation subject row so any prior revision can be derived by replay
(Enhancement B) without a second snapshot store. Events are never deleted by
reconstruction — they are the audit trail.

### D-3 — Relationship behavior is declarative and deterministic

A relationship may carry `metadata.behavior = {"propagate_state": true}`.
When the source entity's state changes, the state propagates to the target
across Active relationships in the same transaction, recorded as state history
with a reason naming the relationship, plus events. Cycle-safe (visited set,
single pass). No hidden execution, no timers, no nondeterminism.

### D-4 — Relationship evolution reuses the evolutions record

The `evolutions` table gains `subject_type` (`entity` default, `relationship`
for Phase 2). Relationship changes (type/metadata/behavior/health) are
recorded as evolutions without replacement — same identity law as entities.

### D-5 — Automation is single-pass, ordered, and bounded

Rules fire once per applied batch, in id order, after the batch's operations
have applied. Actions execute in listed order inside the same transaction.
No recursion within a pass; re-triggering happens only on later batches.
Every firing writes an `AutomationExecuted` event with full arguments —
deterministic and auditable by construction.

### D-6 — Bindings are manifestations

Infrastructure bindings (`bindings` table) attach to entities as
manifestations: deleting or losing a binding never touches entity identity;
tombstones archive bindings with their entity for reconstruction.

### D-7 — History is derived, read-only, and never mutated

`GET /api/history?revision=N` derives the universe at revision N by replaying
the event log from genesis to N. It is a GET: structurally incapable of
altering history. Viewing history never alters history.

### D-8 — Genesis smoke contract: subset, not snapshot (accepted deviation)

**Deviation:** `scripts/smoke_test.py` asserts the Genesis relationship-type
set. Phase 2 adds mandated behavioral types (P2.2), so the assertion changes
from *equality with the 11 Genesis types* to *the 11 Genesis types are all
present* (subset).
**Justification:** the Genesis contract (those 11 types exist, extensible via
config — stated in the Genesis README) is preserved exactly; only the
closed-set assumption is opened, as the Genesis brief itself requires
("Additional relationship types must be extensible through configuration").
No Genesis test is deleted; the count-based check becomes a subset check.
Recorded here per the deviation policy.

### D-9 — Automation evaluates against a pre-pass snapshot

The batch-end automation pass captures the batch's events **and** the
entities'/relationships' states **at pass start**. Every rule in the pass
evaluates the same fixed condition set; actions taken by earlier rules (in id
order) never change what later rules match. Rationale: without the snapshot,
forced evaluation was order-sensitive — a healing rule firing before a
lineage rule could consume the very condition the second rule was matching.
The pass remains single-pass and once-per-rule (D-5); the snapshot extends
determinism from *ordering* to *evaluation inputs*. Found by the P2.8
governance gate `evaluate_rules forces a deterministic pass` and fixed before
acceptance.

---

## Validation evidence

*(appended as each deliverable completes — commands, results, test ids)*

### 2026-11-27 — Phase 2 governance suite created and green

- `python scripts/phase2_test.py` → **97/97 PASS** (after first run 93/96;
  three failures diagnosed: one real determinism flaw fixed as D-9, two test
  sequencing corrections — bindings re-attached before the deletion test).
  Coverage per deliverable:
  - **P2.1** — lifecycle `proposed → active`, relationship evolution rows
    (`subject_type='relationship'`), lineage rows, behavior propagation with
    state history naming the relationship, suspended-link isolation.
  - **P2.2** — Genesis 11 superset preserved; all 9 behavioral types creatable;
    configured total == 20.
  - **P2.3** — agent entities persist as type `Agent`; `add_agent_memory`
    accepted for Agents, rejected for non-Agents (atomic batch).
  - **P2.4** — events filterable by kind and subject; every event revision-
    stamped within range; first-class rows in the universe snapshot.
  - **P2.5** — observation without an `Observes` subscription rejected; with
    subscription recorded; observation history survives identity deletion.
  - **P2.6** — Agent→Agent message delivered and searchable (`phase2-comm-token`);
    message to non-Agent rejected.
  - **P2.7** — binding requires its identity first (atomic batch); invalid
    kind rejected; binding loss never destroys identity; bindings archived in
    the tombstone on deletion and **restored with their identity** by
    reconstruction; validated phase checks Phase 2 references.
  - **P2.8** — rules fire once per batch in id order; `create_lineage` action
    executed; `AutomationExecuted` events recorded; `fire_count` persisted;
    forced `evaluate_rules` binds the pre-pass state subject (D-9);
    `state_is` heals Failed→Recovering inside the same batch without
    recursion; `notify_observer` delivers to the `Observes` subscriber;
    disabled rules never fire.
  - **P2.9** — failing batch rolls back rule creation *and* runs no
    automation (atomicity); export/import roundtrip preserves all Phase 2
    tables; import rejects bindings without identities; deletion → tombstone →
    reconstruction restores the identity with the same id; phases in frozen
    order; Phase 2 tables persist across restart; history index survives
    restart.
  - **Enh B** — derive at earlier revision excludes later identities; derive
    at revision 0 yields an empty universe; viewing history never alters
    history (revision unchanged across reads); out-of-range revision rejected.
  - **Enh C** — `/api/agents` profile: memory count, message traffic,
    Observes relationship; survives restart.
  - **Enh D** — health states in config (6 exact); state colors cover them;
    `Recovering` agent announces `AgentActivated`.
- `python scripts/smoke_test.py` → **87/87 PASS** (re-verified after D-9; the
  D-8 subset contract `relationship_types is a superset of the Genesis 11`).
- `npx tsc --noEmit` (app/) → **clean**.
- `npm run build` → **passes** (61 modules, ~540 ms).
- **Continuity note:** an unplanned system restart occurred during governance
  testing; work resumed with no loss (see `history/HISTORY.md` §9,
  `history/TIMELINE.md` epoch 12).

## Risks

*(appended continuously)*

- **Event log growth** — events are append-only and never pruned; replay and
  derivation read full prefixes. Acceptable at Phase 2 scale (thousands of
  events); a retention/archival policy is deferred work, not silent pruning.
- **Automation breadth** — `on_event` rules match any batch event of the given
  kind; broad rules fire often. Governance answer: rules are explicit,
  user-created, auditable (`AutomationExecuted`), and disableable; no
  system-defined rules ship by default.
- **Snapshot memory in automation** — the pre-pass state snapshot (D-9) loads
  all entity/relationship ids+states per batch; negligible at current scale,
  revisited with the event-log retention work.

## Deferred work

*(appended continuously)*

- Rule authoring UI (create/edit rules from the browser; the ops + API exist).
- Event-log retention/archival policy (size-bounded replay windows).
- Message threads UI (threading is modeled via `thread_id`; no thread view yet).
- Binding visualization in the workspace renderer (bindings listed in
  Inspector; not yet drawn as workspace objects).

## Milestones

- ✅ M2.1 — Behavioral relationship framework + types operational (P2.1, P2.2)
- ✅ M2.2 — Event system + observation + communication operational (P2.4–P2.6)
- ✅ M2.3 — Agent primitive + infrastructure bindings operational (P2.3, P2.7)
- ✅ M2.4 — Semantic automation operational (P2.8)
- ✅ M2.5 — Governance gates green + enhancements A–D (P2.9, Enh A–D)

---

## Completion appendix

<26112718>

**Phase 2 Complete** — Behavioral Relationships: `scripts/phase2_test.py`
**97/97 PASS**. All deliverables P2.1–P2.9 and Enhancements A–D operational;
all exit criteria met (subsystems operational; reconstruction, persistence,
identity-continuity, and governance validation passing). Implementation
commit `5249b8a`.

**Phase 2.1 Complete** — Universal Semantic Ingestion:
`scripts/ingest_test.py` **50/50 PASS**. Heterogeneous representations
normalize into the Canonical AETHER Record with deterministic identity;
format-independent semantic reality proven. Implementation commit `dd42b27`.
Record: `history/PHASE_2_1_UNIVERSAL_SEMANTIC_INGESTION.md`.

**No Genesis regressions** — `scripts/smoke_test.py` **87/87 PASS** in the
same verification pass; the frozen Genesis contract
(`v0.1.0-genesis`) holds exactly (D-8 subset contract is the only, and
directed, adjustment).

**Lineage relationship:**

```
Genesis (v0.1.0-genesis, frozen)          "A semantic universe can exist."
        ↓  extends, never replaces
Phase 2 — Behavioral Relationships        "A semantic universe can behave."
        (events, behavioral relationships, agents, observation,
         communication, bindings, automation, time navigation)
        ↓  extends, never replaces
Phase 2.1 — Universal Semantic Ingestion  "A semantic universe can recognize
        (any representation in,            semantic reality independent of
         one canonical reality out)        representation."
```

Each phase reuses and preserves the previous phase's contracts: Phase 2.1
persists through Phase 2's behavioral engine (so ingested data emits events
and obeys automation), and both run on Genesis's Core Five, schema, and
reconstruction protocol. Genesis remains the permanent historical origin.
