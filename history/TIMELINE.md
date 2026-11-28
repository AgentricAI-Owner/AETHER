# AETHER — Timeline

> Ordered sequence of verified AETHER development epochs. The repository carries
> no commit history before the Genesis baseline, so **sequence is authoritative
> and calendar dates are not asserted** except where known. Each epoch lists the
> evidence that fixes its place in the order.

| # | Epoch | Evidence |
|---|-------|----------|
| 1 | **Original concept** — the build brief defines the semantic-universe purpose, the Core Five, local-first sovereignty, and GPU rendering requirements | `history/ORIGINAL_BRIEF.md` (verbatim source document) |
| 2 | **Core Five formalized** — the five principles become the immutable Genesis data model and configuration | `app/src/core/types.ts`, `app/src/core/primitives.ts`, `config/aether.json` (`primitives` list) |
| 3 | **Semantic engine built** — entity, relationship, state, evolution and persistence engines plus the authoritative in-memory `UniverseStore` and conversational command parser | `app/src/core/*`, empty-universe first launch at revision 0 |
| 4 | **Identity Reconstruction Protocol implemented** — fixed five-phase order, tombstones for deleted manifestations, client + server implementations | `app/src/core/reconstruction.ts`, `server/reconstruct.py` |
| 5 | **Persistence architecture developed** — SQLite (WAL) embedded store, revisioned operation pipeline, IndexedDB local mirror, offline queue, reconnect reconciliation, explicit deletion records | `server/db.py`, `server/engine.py`, `app/src/core/persistenceEngine.ts` |
| 6 | **Rendering architecture developed** — WebGPU-first WGSL pipelines with automatic WebGL2 GLSL fallback, instanced SDF library, uniform-grid culling, overlay labels | `app/src/render/*` |
| 7 | **Direct-manipulation & UI layer completed** — pan/zoom/select/drag/connect/group/inspect/filter/search, command dock, inspector with lineage, legend filters, import confirmation dialog, keyboard shortcuts | `app/src/ui/*`, `app/src/App.tsx` |
| 8 | **Recovery validation** — offline→reconnect replay (queue flushed, revision advanced), export/import round-trip with confirmation, WAL forensic recovery of a wiped workspace restored through the public API | persistence replay test, import round-trip test, `scripts/db_audit.py` |
| 9 | **Rendering fidelity fix (verified defect)** — WGSL shaders missing the GLSL Y-flip caused vertical mirroring on WebGPU; corrected and pixel-verified (≤0.6 px deviation, WebGL unchanged) | `app/src/render/shaders.ts` (both WGSL vertex shaders) |
| 10 | **Genesis verification** — smoke test 87/87, strict typecheck clean, production build passes, scale validated at 1k/2.5k/5k/10k with health-under-load, 60 FPS on both backends, empty first launch | `scripts/smoke_test.py`, `scripts/scale_bench.py`, `scripts/scale_seed.py`, `npm run build` |
| 11 | **Genesis repository hardening & release preparation** — *2026-11-26* — lineage package, release record, branding, governance, Apache-2.0 license, security hygiene, integrity review | `history/`, `GENESIS_RELEASE.md`, `branding/`, `governance/`, `LICENSE`, `NOTICE`, `GENESIS_INTEGRITY_REVIEW.md` |
| 12 | **Post-Genesis Continuity Validation** — <26112710> — *2026-11-27* — Unplanned system restart during Phase 2 governance testing. Repository integrity maintained. Branch integrity maintained. Documentation integrity maintained. Builder continuity maintained. Validation resumed without loss of project context. Continuity demonstrated under unexpected interruption. | `git status` (uncommitted Phase 2 work intact on `phase-2-behavioral-relationships`), re-run of `scripts/smoke_test.py` 87/87 immediately after restart, resumed `scripts/phase2_test.py` to 97/97 |
| 13 | **Phase 2 — Behavioral Relationships Validation** — <26112718> — A semantic universe can behave: events as first-class records, behavioral relationships with declarative state propagation, agent primitive with memory and communication, observation subscriptions, infrastructure bindings as manifestations, deterministic single-pass semantic automation, derived read-only time navigation | `commit 5249b8a`, `scripts/phase2_test.py` **97/97 PASS**, `scripts/smoke_test.py` 87/87, `PHASE_2_BEHAVIORAL_RELATIONSHIPS.md` (decisions D-1..D-9) |
| 14 | **Universal Semantic Ingestion Validation** — <26112718> — AETHER demonstrated that identical semantic reality expressed through different representations produces identical semantic entities, relationships, state, lineage, and persistence. Principle validated: **the format is not the identity.** | `commit dd42b27`, `scripts/ingest_test.py` **50/50 PASS**, `history/PHASE_2_1_UNIVERSAL_SEMANTIC_INGESTION.md`, `PHASE_2_1_UNIVERSAL_INGESTION.md` (decisions DI-1..DI-7) |

## Reading this timeline

- Epochs 1–10 happened before the first public commit; their order is verified
  from the artifacts each epoch produced.
- Epoch 11 is the date the repository became the authoritative public Genesis
  baseline.
- Epochs 12–14 were validated on the branch of authority
  (`phase-2-behavioral-relationships`), descending from the frozen Genesis
  tag `v0.1.0-genesis`.
- Effective <26112718>, new epoch entries carry a timestamp header in the
  `<YYMMddhh>` format (Historical Record Convention).
- Future epochs are recorded by appending here — never by rewriting these rows.
