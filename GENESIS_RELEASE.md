# AETHER — Genesis Release Record

**Release:** Phase 1 — Genesis
**Status:** Verified baseline, hardened for public distribution
**License:** Apache-2.0 (`LICENSE`, `NOTICE`)
**Repository of record:** https://github.com/AgentricAI-Owner/AETHER

This document is the authoritative record of what Genesis is, what it proves,
what it does not yet do, and where it goes next.

---

## 1. Vision

AETHER is a sovereign semantic universe engine where identity, relationships,
state, evolution, and persistence are first-class realities, enabling systems,
agents, knowledge, and infrastructure to exist, evolve, and reconstruct
themselves within a persistent, GPU-accelerated universe.

The representation is not a diagram of the system. **The representation is the
system.** Every visible object in the workspace is a real semantic entity, and
the workspace itself is the authoritative source of truth.

Genesis exists to validate the physics from which all future universes, systems,
agents, clusters, infrastructures and cognitive environments will emerge.

---

## 2. Architectural summary

```
┌─────────────────────────────────────────────────────────────┐
│  Frontend  (app/)  React + TypeScript + Vite               │
│  ┌───────────────────────┐   ┌───────────────────────────┐  │
│  │ core/  semantic engine│   │ render/  GPU layer        │  │
│  │  five primitives      │──▶│  WebGPU first (WGSL)      │  │
│  │  authoritative store  │   │  WebGL2 fallback (GLSL)   │  │
│  │  command parser       │   │  instanced SDF, culling   │  │
│  │  reconstruction       │   │  knows nothing semantic   │  │
│  └──────────┬────────────┘   └───────────────────────────┘  │
└─────────────┼───────────────────────────────────────────────┘
              │  REST (localhost only) — revisioned operations
┌─────────────▼───────────────────────────────────────────────┐
│  Embedded engine  (server/)  Python + FastAPI               │
│  engine.py    deterministic semantic operations             │
│  db.py        SQLite (WAL), embedded, portable, revisioned  │
│  reconstruct.py  Identity Reconstruction Protocol           │
│  embeddings.py   local inference + offline fallback         │
│  gpu.py        CUDA/compute abstraction (never rendering)   │
│  config.py     config/aether.json loader                    │
└─────────────────────────────────────────────────────────────┘
              │
        data/aether.sqlite   (the universe — one portable file)
```

**Separation of concerns (architectural law):**

- The rendering layer (`app/src/render`) receives typed instance buffers and
  paints them; it has no notion of entity types, states or relationships.
- Compute acceleration (`server/gpu.py`) serves vector operations, graph
  analysis and embeddings — never rasterisation.
- Manifestations (position, shape, colour, size) are replaceable. **Identity is
  not.**

**Sovereignty:** local-first and offline-capable. No cloud, no SaaS, no vendor
lock-in, no external database server, no remote execution. After a one-time
`npm install` the application is fully functional with no internet connection.

---

## 3. The Core Five

| Primitive | Genesis meaning |
| --- | --- |
| **Identity** | A globally unique, stable `id`. Assigned once, never changed, survives everything. |
| **Relationship** | Independent semantic objects with their own id, type, state, health and history. |
| **State** | Current reality. Every transition is recorded; every state has a visual indicator. |
| **Evolution** | Adaptation of properties, roles, capabilities and representation **without replacement**. |
| **Persistence** | Continuity across destruction, migration, corruption, upgrades and OS replacement. |

Everything else — servers, agents, databases, humans, workflows, organisations,
knowledge, infrastructure — is an entity built from the same definition.

The governing identity law: **Identity may evolve. Identity may not be
replaced.**

---

## 4. Validation summary

Genesis is verified by evidence, not assertion:

| Check | Result |
| --- | --- |
| Acceptance test (`python scripts/smoke_test.py`) | **87/87 PASS** — create, connect, evolve, delete, reconstruct, export, import through the public API |
| Typecheck (`npx tsc --noEmit`) | clean (strict) |
| Production build (`npm run build`) | passes |
| First launch | empty universe, revision 0 |
| Direct manipulation | pan, zoom, select, drag, connect, group, inspect, filter, search, keyboard shortcuts verified in-browser on the shipped build |
| Rendering fidelity | every rendered node within **0.6 px** of its store position (WebGPU after Y-flip fix; WebGL unchanged) |
| Rendering performance | **60 FPS** sustained on both WebGPU and WebGL2 |

---

## 5. Reconstruction summary

The Identity Reconstruction Protocol is fixed and non-negotiable:

```
1. identity         → names, roles, classifications, purposes, lineage
2. relationships    → the graph between recovered identities
3. knowledge        → metadata, capabilities, embeddings
4. manifestation    → rebuild positions/representations
5. validated        → prove identity continuity
```

Deletion removes a **manifestation**; the identity is written to a tombstone so
reconstruction can restore it. Verified end-to-end: an entity created → evolved →
tombstoned → reconstructed retained the same id throughout, with identity
continuity proven at phase 5.

---

## 6. Scale validation summary

Bulk write loads were run through the public API at increasing scale with a
background probe measuring `/api/health` and `/api/universe` latency *during*
the writes:

| Entities | Result |
| --- | --- |
| 1,000 | accepted; engine responsive under load |
| 2,500 | accepted; engine responsive under load |
| 5,000 | accepted; engine responsive under load |
| 10,000 | accepted; engine responsive under load; sustained 60 FPS with uniform-grid culling |

Uniform-grid culling means only on-screen entities are packed each frame, so
interactive performance scales with *visible* entities, not total universe size.

---

## 7. Recovery validation summary

Persistence was treated as the highest-order capability and validated under
real failure conditions:

- **Offline → reconnect replay** — with the engine stopped, an operation queued
  in the IndexedDB local mirror (queue depth 1). On engine restart the queue
  automatically reconciled into SQLite and the revision advanced (89 → 90) with
  the operation persisted. Reconnection is armed on any push/flush failure.
- **Export / import round-trip** — a full universe bundle exports and re-imports
  losslessly; import is gated by a confirmation dialog showing current vs
  incoming entity/relationship counts; import preserves the identity archive
  (tombstones are not wiped).
- **Deletion integrity** — deletions travel as explicit `deleted` records, so a
  stale client row can never resurrect a removed entity after reconnect.
- **WAL forensic recovery** — an accidental import wipe of the working universe
  was fully recovered from the SQLite write-ahead log: exact entity,
  relationship, state and lineage rows were reconstructed and restored through
  the public import API, then verified against a pre-incident backup.
- **Process continuity** — the engine persists on a revisioned pipeline with
  keep-alive snapshots that never clobber an in-flight operation.

---

## 8. Known limitations (Genesis)

1. **Phase 1 scope only.** No agent execution, no live infrastructure bindings,
   no multi-universe federation — these are explicitly future phases.
2. **Single-user, localhost.** The API binds to localhost with no authentication
   layer; it is a desktop-first, single-operator tool by design.
3. **Embeddings are optional.** Ollama (`127.0.0.1:11434`) accelerates semantic
   search when present; a deterministic offline hash embedder always works, but
   semantic quality is lower without a local model. Ollama calls are bounded by
   a timeout and circuit breaker.
4. **CUDA is opportunistic.** `server/gpu.py` detects CUDA/torch and falls back
   to numpy, then pure Python; no capability is lost, only speed.
5. **Windows-first launcher.** `aether.bat` / `scripts/run-aether.ps1` are the
   supported launch path; other platforms run `python -m server` + `npm run dev`
   manually.
6. **Rendering backend depends on the browser.** WebGPU requires a
   WebGPU-capable browser; everything else falls back to WebGL2 automatically.
7. **Scale ceiling not formally certified beyond 10,000** seeded entities;
   interactive rendering is culling-bound and validated to 10k with 60 FPS.

---

## 9. Future roadmap

- **Phase 2** — behavioural relationships, agent primitives, live
  infrastructure bindings.
- **Phase 3** — multi-universe federation, cluster topology, cognitive
  environments.
- **Throughout** — identity continuity is never traded for convenience.

Governance for all future work is defined in `governance/GOVERNANCE.md`;
contribution expectations in `governance/CONTRIBUTING.md`.

---

## 10. What has already been proven (continuity note)

If you are reading this without the original developers present: Genesis is
complete and verified. The Core Five are implemented and enforced, the
Identity Reconstruction Protocol proves identity continuity end-to-end,
persistence survives process death and connectivity loss, recovery from data
loss has been demonstrated, rendering runs at 60 FPS on both backends, and the
full acceptance suite passes 87/87. Read `history/HISTORY.md` for how it got
here, `governance/GOVERNANCE.md` for what may never change, and this document
for what remains.
