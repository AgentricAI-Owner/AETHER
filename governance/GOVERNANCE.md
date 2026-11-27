# AETHER — Governance

**Applies to:** all contributions to AETHER, in any phase.
**Authority:** the Genesis laws below are not open to revision by ordinary
contribution. Changing them requires an explicit, recorded decision by the
project owner (AgentricAI).

---

## 1. Purpose

AETHER must remain understandable and continuous over years, possibly without
its original developers. This document records the architectural laws, the
constraints every contribution must respect, and how work is proposed, reviewed
and merged.

---

## 2. Architectural laws (Genesis)

These laws are derived from the original build brief
(`history/ORIGINAL_BRIEF.md`) and the verified Genesis baseline
(`GENESIS_RELEASE.md`). They are **not** subject to feature-driven change.

### Law 1 — The Core Five are immutable

Identity, Relationship, State, Evolution, and Persistence are the only Genesis
primitives. All functionality must derive from combinations of them. Adding a
sixth primitive, or redefining one of the five, is a Genesis-law change and
requires owner decision.

### Law 2 — Identity may evolve. Identity may not be replaced.

- Every entity has a globally unique `id`, assigned once and never changed.
- Names, types, roles, capabilities, metadata and manifestation may evolve.
- Deletion removes a manifestation; the identity is written to a tombstone.
- Reconstruction must restore identity with continuity proven.
- **No feature may trade identity continuity for convenience.**

### Law 3 — Relationships are first-class

Relationships are independent semantic objects with their own id, type, state
and history — never metadata attached to an entity. Uniqueness is enforced on
(type, source, target).

### Law 4 — The representation is the system

Every visible object in the workspace is a real semantic entity. The workspace
is the authoritative source of truth. Features that make the canvas a passive
"view" of some other system violate this law.

### Law 5 — Separation of concerns

- The rendering layer (`app/src/render`) knows nothing about semantics; it
  paints typed instance buffers.
- Compute acceleration (`server/gpu.py`) serves vector/graph/embedding work and
  **never** rasterisation.
- The semantic engine (`app/src/core`, `server/`) never depends on rendering.

### Law 6 — Local-first sovereignty

No cloud services, no SaaS, no vendor lock-in, no mandatory external database,
no remote execution. The application must remain fully functional offline after
installation. New dependencies require justification under this law.

### Law 7 — GPU rendering with graceful degradation

WebGPU is the primary target; WebGL2 is the automatic fallback. No capability
may exist on one backend that is missing on the other. Renderers must agree on
coordinate conventions (identical clip-space conversion verified by test).

### Law 8 — Persistence is the highest-order capability

The universe persists through a revisioned operation pipeline over embedded
SQLite, with an offline mirror and reconciliation. Any change that can lose
identity, relationships, state, or lineage under process death, connectivity
loss, or import/export is a defect, however small.

### Law 9 — The universe starts empty

First launch opens an empty universe at revision 0. No seeded demo data, no
onboarding content, no defaults that pretend to be user data.

### Law 10 — Conversation and manipulation are equal front-ends

Every conversational command compiles to the same deterministic operations as
direct manipulation. Commands must never bypass the engines.

---

## 3. Contribution constraints (summary)

| Area | Constraint |
| --- | --- |
| Identity | Ids immutable; tombstones preserved; reconstruction verified |
| Relationships | First-class objects; uniqueness on (type, source, target) |
| State | Every transition recorded and visually indicated |
| Evolution | Without replacement; lineage recorded |
| Persistence | Revisioned ops; explicit deletion records; offline queue; no data loss |
| Rendering | WebGPU first, WebGL2 fallback, pixel-consistent coordinates |
| Sovereignty | Offline-capable; local-first; justified dependencies only |
| Scope | No arbitrary feature expansion; no architecture redesign |

See `CONTRIBUTING.md` for the process side.

---

## 4. Work phases

- **Genesis (Phase 1)** — complete and verified. The baseline is frozen except
  for defect fixes, documentation, hardening, and governance.
- **Phase 2** — behavioural relationships, agent primitives, live
  infrastructure bindings.
- **Phase 3** — multi-universe federation, cluster topology, cognitive
  environments.

Phase progression does not relax Genesis laws; later phases are built *on* them.

---

## 5. Decision process

1. **Ordinary changes** (bug fixes, docs, tests, reversible improvements):
   open a pull request; review per `CONTRIBUTING.md`; merge when checks pass.
2. **Sensitive changes** (new runtime dependency, persistence schema, op
   pipeline, renderer coordinate conventions, public API): require explicit
   review against Laws 5–8 and a test demonstrating no regression.
3. **Genesis-law changes** (any change to Laws 1–10): not accepted via ordinary
   contribution. Must be proposed as a written rationale and decided by the
   project owner, recorded in `history/MILESTONES.md` and the release record.

## 6. Review expectations

- Every change states *what* it does and *how it was verified*.
- Verification = the acceptance suite (`python scripts/smoke_test.py`, expected
  87/87), `npm run build`, and `npx tsc --noEmit`, plus any test relevant to
  the change.
- Identity-continuity claims must be evidenced (ids observed before and after).
- Documentation changes are reviewed for accuracy against the code, not just
  prose quality.
- Nothing is merged that has not been verified.

## 7. Stewardship

- Project owner: **AgentricAI** (`github.com/AgentricAI-Owner/AETHER`).
- The README, `GENESIS_RELEASE.md`, and this file are the canonical public
  account of what AETHER is, why it exists, and what may never change.
- History is append-only: `history/` records verified milestones; it is never
  rewritten to fit a newer narrative.
