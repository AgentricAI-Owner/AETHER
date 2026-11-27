# AETHER — Phase 1: Genesis

**A standalone, GPU-accelerated Semantic Universe Engine.**

AETHER is a sovereign semantic universe engine where identity, relationships,
state, evolution, and persistence are first-class realities, enabling systems,
agents, knowledge, and infrastructure to exist, evolve, and reconstruct
themselves within a persistent, GPU-accelerated universe.

AETHER is not a visual editor, an IDE, a workflow tool, a whiteboard, a diagramming
application, an agent framework, or an infrastructure dashboard. It is the foundational
physics of a semantic universe: a persistent, infinite spatial workspace in which every
visible object is a real semantic entity — with identity, metadata, relationships, state
and persistence — and in which the workspace itself is the authoritative source of truth.

The representation is not a diagram of the system. **The representation is the system.**

---

## The Core Five

Every capability in AETHER derives from five immutable primitives:

| Primitive       | Meaning in Genesis                                                                 |
| --------------- | ---------------------------------------------------------------------------------- |
| **Identity**    | A globally unique, stable `id`. Assigned once, never changed, survives everything.  |
| **Relationship**| Independent semantic objects with their own id, type, state, health and history.    |
| **State**       | Current reality. Every transition is recorded; every state has a visual indicator.  |
| **Evolution**   | Adaptation of properties, roles, capabilities and representation **without replacement**. |
| **Persistence** | Continuity across destruction, migration, corruption, upgrades and OS replacement.  |

Everything else — servers, agents, databases, humans, workflows, organisations, knowledge,
infrastructure — is an entity built from the same definition.

---

## Quick start (portable, offline, Windows-first)

```powershell
# one-time setup (needs network once, for npm packages)
cd app
npm install
cd ..

# launch: builds the frontend if needed, starts the embedded engine, opens the browser
.\aether.bat
```

or explicitly:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\run-aether.ps1 -Port 8765
```

Development mode (hot reload):

```powershell
# terminal 1 — embedded engine
python -m server            # http://127.0.0.1:8765

# terminal 2 — frontend
cd app
npm run dev                 # http://127.0.0.1:5173 (proxies /api to the engine)
```

After installation the application is **fully functional with no internet connection**:
no cloud services, no SaaS, no vendor lock-in, no external database server, no remote
execution.

---

## Repository guide

| Document | Purpose |
| --- | --- |
| [`GENESIS_RELEASE.md`](GENESIS_RELEASE.md) | **Authoritative Genesis release record** — vision, architecture, validation, limitations, roadmap |
| [`history/HISTORY.md`](history/HISTORY.md) | Historical evolution of AETHER (verified milestones only) |
| [`history/TIMELINE.md`](history/TIMELINE.md) | Ordered sequence of development epochs with evidence |
| [`history/MILESTONES.md`](history/MILESTONES.md) | Verified milestones and what each one proved |
| [`history/ORIGINAL_BRIEF.md`](history/ORIGINAL_BRIEF.md) | The verbatim original build brief (primary source) |
| [`branding/BRAND.md`](branding/BRAND.md) | Approved AgentricAI identity, messaging and descriptions |
| [`governance/GOVERNANCE.md`](governance/GOVERNANCE.md) | Architectural laws and constraints that may not change |
| [`governance/CONTRIBUTING.md`](governance/CONTRIBUTING.md) | Contribution, verification and review expectations |
| [`GENESIS_INTEGRITY_REVIEW.md`](GENESIS_INTEGRITY_REVIEW.md) | Final hardening report for the Genesis baseline |
| [`LICENSE`](LICENSE) / [`NOTICE`](NOTICE) | Apache-2.0 license and attribution |

**Identity may evolve. Identity may not be replaced.**

---

## Phase 1 success criteria

> Open AETHER → enter an empty semantic universe → create entities → establish
> relationships → assign state → persist → close → reopen → observe full continuity of
> identity and relationships.

Verified end-to-end by `python scripts/smoke_test.py`, which drives the whole protocol
through the public API: create, connect, evolve, delete, reconstruct, export, import.

---

## Architecture

```
AETHER/
├── app/                      React + TypeScript + Vite frontend
│   └── src/
│       ├── core/             ★ the semantic engine (pure, UI-free)
│       │   ├── types.ts               five-primitive data model
│       │   ├── primitives.ts          Genesis defaults & config
│       │   ├── entityEngine.ts         Identity primitive
│       │   ├── relationshipEngine.ts  Relationship primitive
│       │   ├── stateEngine.ts         State primitive
│       │   ├── evolutionEngine.ts     Evolution primitive
│       │   ├── persistenceEngine.ts   Persistence primitive (SQLite ↔ IndexedDB mirror)
│       │   ├── store.ts               authoritative in-memory universe + indexes
│       │   ├── commandParser.ts        conversational → deterministic operations
│       │   ├── reconstruction.ts       Identity Reconstruction Protocol
│       │   └── search.ts               offline-capable semantic search
│       ├── render/           ★ GPU rendering layer (knows nothing about semantics)
│       │   ├── backend.ts              WebGPU-first, WebGL2 automatic fallback
│       │   ├── webgpuBackend.ts        WGSL instanced pipelines
│       │   ├── webglBackend.ts         GLSL instanced pipelines
│       │   ├── shaders.ts              instance layouts + SDF shape library
│       │   ├── renderer.ts             culling, instance packing, picking, labels
│       │   ├── camera.ts               infinite pan/zoom workspace
│       │   └── spatialIndex.ts         uniform grid (culling, hit-testing)
│       ├── ai/               AI integration preparation
│       │   ├── embeddings.ts           Ollama-compatible + deterministic offline
│       │   └── semanticIndex.ts        local vector index, incremental
│       ├── layout/           manifestation layout (recomputable, never identity)
│       └── ui/               panels, command bar, inspector, legend, dialogs
├── server/                   Python 3.14 + FastAPI embedded engine
│   ├── main.py               REST surface + static hosting of app/dist
│   ├── db.py                 SQLite (stdlib) embedded portable store
│   ├── engine.py             deterministic semantic operation engine
│   ├── reconstruct.py        Identity Reconstruction Protocol
│   ├── embeddings.py         local inference + offline embedding fallback
│   ├── gpu.py                CUDA/compute abstraction (separate from rendering)
│   └── config.py             config/aether.json loader
├── config/aether.json        relationship types, states, colours — extensible
├── data/aether.sqlite        the universe (portable single file)
└── scripts/
    ├── run-aether.ps1       portable launcher
    └── smoke_test.py         Phase 1 acceptance test
```

### Separation of concerns (architectural law)

* **Rendering acceleration** (`app/src/render`) and **semantic engine logic**
  (`app/src/core` + `server/`) never mix. The renderer receives typed instance buffers
  and paints them; it has no notion of entity types, states or relationships.
* **CUDA / compute acceleration** (`server/gpu.py`) serves vector operations, graph
  analysis, embeddings and future agent execution — never rasterisation.
* **Manifestations** (position, shape, colour, size) are replaceable. Identity is not.

---

## Rendering

| Path      | Technology                                  |
| --------- | ------------------------------------------- |
| Primary   | **WebGPU** (WGSL, instanced pipelines)      |
| Fallback  | **WebGL2** (GLSL, instanced pipelines) — automatic when WebGPU is unavailable |

* Entities are instanced SDF quads (orb, hex node, cube, prism, ring, core, arrowhead).
* Relationships are instanced line quads with flow animation and arrowheads.
* State pulse, selection ring and health glow are computed **in the shader**.
* Uniform-grid culling means only on-screen entities are packed each frame; the engine
  scales to tens of thousands of visible entities.
* Labels are drawn on a crisp text overlay layer above the GPU surface.

Rendering backend is shown live in the top bar (`gpu: WebGPU` / `gpu: WebGL2`), along
with FPS, entity/link counts and the current persistence revision.

---

## Commands (conversational → deterministic)

Every phrase compiles to an explicit operation executed by the same engines that direct
manipulation uses. Conversation and clicking are two front-ends for identical physics.

| Command | Effect |
| --- | --- |
| `Create Entity Alpha` | mint an identity |
| `Create Server Node Gateway` | classify while creating |
| `Connect Alpha To Beta as Depends_On` | first-class relationship |
| `Alpha depends on Beta` | natural phrasing |
| `Set State Beta to Learning` | state transition + history |
| `Rename Entity Alpha to Alpha Prime` | name evolves, **id unchanged** |
| `Inspect Entity Alpha` | open inspector |
| `Show Relationships` / `Show Relationships of Alpha` | reveal the graph |
| `Display Lineage Alpha` | identity continuity over time |
| `Evolve Alpha type=Server, roles=ingress` | evolution without replacement |
| `Group Alpha, Beta as Cluster` | containment via `Contains` |
| `Search knowledge` | lexical + vector semantic search |
| `Reconstruct` | run the Identity Reconstruction Protocol |
| `Export Universe` / `Import Universe` | portable universe bundle |
| `Help` | full reference |

**Direct manipulation:** pan (drag), zoom (scroll), select (click / shift-click),
move (drag an entity), create (double-click empty space), connect (shift-drag from one
entity onto another), inspect (right-click), filter (legend + browser panel),
search (`Ctrl+K`), fit (`F`), delete (`Delete` — identity retained).

Default relationship types: `Connected_To`, `Depends_On`, `Communicates_With`, `Hosts`,
`Contains`, `Uses`, `Owns`, `Reports_To`, `Creates`, `Observes`, `Extends` — extended by
editing `config/aether.json`.

Default states: `Active`, `Inactive`, `Learning`, `Rebuilding`, `Healthy`, `Failed`,
`Corrupted`, `Evolving`, `Unknown` — custom states are accepted and inherit a default
indicator until configured.

---

## Persistence & the Identity Reconstruction Protocol

Storage preference order honoured by Genesis: **SQLite (embedded, stdlib driver)** →
**embedded graph storage semantics in SQL** → **IndexedDB local mirror** (browser-side).
No external database server is required in Phase 1.

Fallback chain:

1. **Embedded engine** — FastAPI + SQLite on `127.0.0.1`, authoritative, revisioned.
2. **Local mirror** — automatic IndexedDB snapshot + pending-operation queue when the
   engine is unreachable, so the universe survives process death and connectivity loss.
3. **Reconciliation** — the queue replays into SQLite when the engine returns.

Reconstruction order is fixed and non-negotiable:

```
1. identity         → names, roles, classifications, purposes, lineage
2. relationships    → the graph between recovered identities
3. knowledge        → metadata, capabilities, embeddings
4. manifestation    → rebuild positions/representations
5. validated        → prove identity continuity
```

Deletion removes a **manifestation**; the identity is written to a tombstone so
reconstruction can restore it. The protocol is available from the toolbar, from the
`Reconstruct` command, and from `python scripts/smoke_test.py`.

---

## API surface (localhost only)

```
GET  /api/health        engine status, storage path, primitive list
GET  /api/universe       full snapshot: entities, relationships, states, evolutions, lineage
POST /api/operations     deterministic op batch → canonical records + revision
POST /api/reconstruct    run the Identity Reconstruction Protocol
GET  /api/export         portable universe bundle
POST /api/import         restore a bundle
GET  /api/search?q=      semantic/lexical search
POST /api/embed          embeddings (Ollama if present, offline hash otherwise)
GET  /api/gpu            CUDA / torch / Ollama capability report
GET  /api/stats          counts, storage size, uptime
```

---

## AI integration preparation

* **Ollama-compatible** local inference (`127.0.0.1:11434`) — used automatically when a
  local model daemon is running; otherwise a deterministic offline embedder takes over.
* **CUDA-capable compute abstraction** (`server/gpu.py`) — detects CUDA/torch/numpy,
  exposes `matmul` and similarity operations for graph traversal optimisation, embedding
  generation and future agent execution. Strictly separate from the renderer.
* **Vector embedding subsystem + local semantic index** — incremental, rebuilt as the
  universe evolves, fully offline.

---

## Tests

```powershell
python scripts\smoke_test.py   # Phase 1 acceptance test, run from the repo root
cd app; npm run typecheck       # strict TypeScript
cd app; npm run build           # production bundle
```

---

## Roadmap (post-Genesis)

* Phase 2 — behavioural relationships, agent primitives, live infrastructure bindings
* Phase 3 — multi-universe federation, cluster topology, cognitive environments
* Throughout: identity continuity is never traded for convenience.

Genesis exists to validate the AETHER Core Five and establish the physics from which all
future universes, systems, agents, clusters, infrastructures and cognitive environments
will emerge.

---

## License

Licensed under the Apache License, Version 2.0 — see [`LICENSE`](LICENSE) and
[`NOTICE`](NOTICE). Copyright 2026 AgentricAI.
