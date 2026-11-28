# AETHER — Milestones

> Verified project milestones only. Each milestone states what was proven and
> the evidence. Nothing is recorded here that was not demonstrated.

## M1 — Genesis brief accepted

**Proven:** the project scope was fixed as a sovereign semantic universe engine
derived from five immutable primitives, local-first and offline-capable, with
GPU rendering and strict rendering/engine separation.

**Evidence:** [`history/ORIGINAL_BRIEF.md`](ORIGINAL_BRIEF.md).

---

## M2 — Core Five formalized and enforced

**Proven:** Identity, Relationship, State, Evolution and Persistence exist as
the only Genesis primitives; every engine, command and config derives from them;
the primitive list is declared in configuration.

**Evidence:** `config/aether.json`, `app/src/core/types.ts`,
`app/src/core/primitives.ts`.

---

## M3 — Semantic engine operational

**Proven:** entities, first-class relationships, state transitions with history,
evolution without replacement, an authoritative in-memory `UniverseStore`, and a
command parser that compiles conversation into the same deterministic operations
as direct manipulation. The universe starts empty on first launch.

**Evidence:** `app/src/core/*`, first-launch verification at revision 0.

---

## M4 — Identity Reconstruction Protocol verified

**Proven:** the fixed five-phase protocol
(`identity → relationships → knowledge → manifestation → validated`) restores a
tombstoned entity with **identity continuity proven** — the id assigned at
creation is the id verified after reconstruction, across evolution and deletion.

**Evidence:** `app/src/core/reconstruction.ts`, `server/reconstruct.py`,
end-to-end reconstruction test (5 phases reported, id preserved).

---

## M5 — Persistence architecture verified

**Proven:** local-first persistence with a revisioned operation pipeline over
embedded SQLite (WAL), an IndexedDB local mirror, an offline operation queue,
and automatic reconciliation when the engine returns. Deletions are carried
explicitly so the client never resurrects removed entities.

**Evidence:**
- Offline → reconnect replay: op queued with the engine down, queue flushed on
  reconnect, revision advanced (89 → 90), operation persisted.
- `server/db.py`, `app/src/core/persistenceEngine.ts`.

---

## M6 — Rendering architecture verified

**Proven:** WebGPU-first (WGSL) rendering with automatic WebGL2 (GLSL)
fallback, instanced SDF shapes, in-shader state/selection/health effects,
uniform-grid culling, and live backend telemetry — no semantic knowledge in the
rendering layer.

**Evidence:** `app/src/render/*`, live top bar (`gpu: WebGPU` / `gpu: WebGL2`),
FPS counters.

---

## M7 — Rendering fidelity defect found and fixed

**Proven:** a real defect — WGSL vertex shaders missing the Y-flip present in
GLSL — caused WebGPU to render the universe vertically mirrored. Both WGSL
shaders were corrected and re-verified at pixel level: every rendered node
within **0.6 px** of its store position; WebGL path unchanged.

**Evidence:** `app/src/render/shaders.ts`, pixel-level position verification.

---

## M8 — Recovery validation completed

**Proven:** the universe survives process death, connectivity loss, and
accidental data loss:

- **Export/import round-trip** — lossless, gated by a confirmation dialog
  showing current vs incoming counts, and import preserves the identity archive
  (tombstones).
- **WAL forensic recovery** — an accidental import wipe was fully recovered from
  the SQLite WAL: exact entity, relationship, state and lineage rows restored
  through the public import API and verified against a pre-incident backup.

**Evidence:** import/export round-trip test, `scripts/db_audit.py`,
restored-workspace verification (6 entities, 2 links, 7 states, 7 lineage rows).

---

## M9 — Genesis verification (acceptance)

**Proven:** the Phase 1 success criterion holds end-to-end — open an empty
universe, create entities, establish relationships, assign state, persist,
close, reopen, and observe full continuity of identity and relationships.

**Evidence:**
- `python scripts/smoke_test.py` → **87/87 PASS**
- `npx tsc --noEmit` → clean; `npm run build` → passes
- Scale validation at **1,000 / 2,500 / 5,000 / 10,000** entities with
  health-under-load probes responsive during bulk writes
- **60 FPS** sustained on WebGPU and WebGL2
- First launch confirmed empty at revision 0

---

## M10 — Public Genesis baseline established

**Proven:** the repository of record is hardened for long-term public evolution:
historical lineage package, authoritative Genesis release record, branding
package, governance package, Apache-2.0 license + NOTICE, sanitized working
tree, verified dependency documentation, and a Genesis Integrity Review.

**Evidence:** `history/`, `GENESIS_RELEASE.md`, `branding/`, `governance/`,
`LICENSE`, `NOTICE`, `GENESIS_INTEGRITY_REVIEW.md`, clean `git status`.

---

## M11 — Universal Semantic Ingestion

<26112718>

**Status:** Verified

**Evidence:** `scripts/ingest_test.py` → **50/50 PASS** (with
`scripts/smoke_test.py` 87/87 and `scripts/phase2_test.py` 97/97 in the same
verification pass — no Genesis or Phase 2 regressions). Record:
[`PHASE_2_1_UNIVERSAL_SEMANTIC_INGESTION.md`](PHASE_2_1_UNIVERSAL_SEMANTIC_INGESTION.md).

**Description:** Format representation became independent of semantic identity.
Identical information in JSON, YAML, TOML and XML normalizes into identical
semantic entities — the same deterministic identities, relationships, state,
lineage and persistence — and re-ingestion across formats is recognized as
the same identities. No ingestion path bypasses normalization; no semantic
logic depends on source format.

**Proof:** The format is not the identity.
