# AETHER Phase 2.1 — Universal Semantic Ingestion

**Branch of authority:** `phase-2-behavioral-relationships`
**Genesis reference:** `v0.1.0-genesis` (frozen — never rewritten)
**Directive:** Builder Directive — Phase 2.1 Universal Semantic Ingestion (Approved Phase 2 Revision)
**Status:** VALIDATED — ingest_test 50/50, smoke 87/87, phase2_test 97/97, tsc clean, build passing
**Maintained continuously.** Every architectural decision traceable; every accepted deviation justified.

> **Historical statement.** *"The format is not the identity."* Just as
> manifestations may change while identities persist, data formats may vary
> while semantic meaning remains constant. The universe understands the
> meaning, not the container.

---

## Constitutional constraints (immutable)

Identity may evolve. Identity may not be replaced. Relationships are
first-class entities. Persistence is mandatory. Reconstruction precedes
replacement. Manifestation is not identity. The representation is the system.
Genesis is permanent. Phase 2.1 extends Genesis; it does not replace it.

**New principle formalized:** *Format is not identity. Format is not meaning.
Format is not persistence.* Input format is a manifestation layer; semantic
meaning is the authoritative layer.

---

## Objective

AETHER must not require external systems to conform to a specific data
representation. The Universal Semantic Ingestion Layer accepts heterogeneous
representations and normalizes them into the Canonical AETHER Record
(Identity, Relationships, State, Evolution, Persistence). No ingestion path
bypasses normalization; no semantic logic depends on source format.

## Pipeline (implemented exactly as directed)

```
External Source → Parser → Normalizer → Canonical AETHER Record
  → Identity Assignment → Relationship Discovery → Persistence
  → Behavioral Processing → Semantic Universe
```

Implementation: `server/ingest.py`. Persistence and behavioral processing run
through the standard operation engine (`engine.apply_operations`) — the same
contract as every other mutation — so events, state history, lineage,
automation, and reconstruction behave identically for ingested and native data.

## Deliverables checklist

| ID | Deliverable | Status | Evidence |
|----|-------------|--------|----------|
| I-1 | Parsers: JSON, NDJSON, YAML, TOML, XML, CSV, Markdown, plain text, SQL export, Python dicts/objects | ✅ | `server/ingest.py` (all stdlib/PyYAML — no new dependencies); ingest_test acceptance gates (9/9 formats import without modification) |
| I-2 | Normalizer → Canonical AETHER Record | ✅ | node-tree IR → `{entities, relationships, unresolved}`; ingest_test equivalence + no-format-leakage gates |
| I-3 | Deterministic identity assignment | ✅ | `ing_<sha1(path,name,type)[:12]>`; identical ids across formats and runs (ingest_test determinism gates) |
| I-4 | Relationship discovery | ✅ | structural `Contains`, declared reference keys (`depends_on`→`Depends_On`, `part_of` inversion, ...), SQL foreign keys → `Depends_On`; all deterministic (ingest_test relationship gates) |
| I-5 | Persistence + behavioral processing via standard ops | ✅ | events, automation, lineage recorded for ingested data; behavioral parity gates (automation fires identically for JSON and YAML) |
| I-6 | REST surface: `POST /api/ingest`, `POST /api/ingest/preview` | ✅ | JSON envelope or raw body; format from body or query; parser errors are 400, never 500 |
| I-7 | Client: Ingest dialog (paste/open file, auto-detect, preview, persist) | ✅ | `app/src/ui/IngestDialog.tsx`, TopBar Ingest button |
| I-8 | Governance tests (directive validation requirements) | ✅ | `scripts/ingest_test.py` — 50 checks, all passing |
| I-9 | Future format hooks (GraphML, RDF, JSON-LD, OpenAPI, K8s, ...) | ✅ (architecture) | one parser function + registry entry; nothing downstream changes (documented in module docstring) |

## Architectural decisions (traceable)

### DI-1 — A format-independent node tree is the only interchange point

Every parser reduces its format to one node IR: `{name, type_hint, props,
children, refs, purpose, state}`. The normalizer only ever sees this tree —
source formats cannot leak into semantics (ingest_test asserts entity data
never carries format markers). Adding GraphML/RDF/JSON-LD later means adding
one parser that emits the same node tree; identity assignment, relationship
discovery, persistence and behavior are untouched.

### DI-2 — Identity is derived from normalized structure, not from the source

`entity_id = "ing_" + sha1({path, name, type})[:12]` — deterministic across
formats, runs, and machines; no wall-clock, no randomness. Consequence (by
design): identical information in any supported format produces *identical
semantic entities* — ingesting the YAML form after the JSON form is a no-op
because the entities already exist.

### DI-3 — Identity includes structural position and classification

`{path, name, type}` — the same value at a different structural position is a
different identity (e.g., the same "alice" under two different parents).
Rationale: relationships and containment are semantic content; collapsing
distinct positions would destroy discovered structure. Name collisions are
handled by the engine's deterministic de-duplication (never silent merges).

### DI-4 — Re-ingestion never replaces identity (no upsert)

- Identical content for an existing identity → skipped (idempotent no-op).
- Different content for an existing identity → **conflict reported, entity
  untouched**. Ingestion never overwrites: "Identity may not be replaced"
  applies to ingested identities exactly as to native ones.
- A changed display name is a *different identity* (DI-2/DI-3), not an update.

### DI-5 — Reference keys are a fixed, small, deterministic table

`depends_on`→`Depends_On`, `part_of`/`parent` inverted to `Contains`,
`hosted_on` inverted to `Hosts`, plus the behavioral verbs (`observes`,
`monitors`, `protects`, `maintains`, `triggers`, `governs`, ...). Reference
values resolve deterministically: display name → full key → last key segment.
Unresolved references are **reported, never invented** — no phantom entities.

### DI-6 — Malformed structured content degrades to text, never errors

Detection is ordered (JSON → NDJSON → XML → TOML → SQL → CSV → Markdown →
YAML → text); content that fails every structured parse ingests as a text
document. Universal ingestion never rejects information it can read as text,
and parser failures surface as HTTP 400 with a reason — never 500, never a
partial write.

### DI-7 — SQL exports normalize relationally

`CREATE TABLE` → Table entities with column metadata; `INSERT` rows → row
entities named by primary key; `<column>_id` foreign keys → `Depends_On`
relationships to the referenced row. Deterministic subset documented in the
module (dump-style dumps; constraints parsed for column extraction only).

## Validation evidence (2026-11-27)

- `python scripts/ingest_test.py` → **50/50 PASS**. Directive requirements
  proven:
  - **Format equivalence** — identical information in JSON / YAML / TOML /
    XML normalizes to *identical entity ids and relationships*, including
    state extraction (`state: Healthy` consumed as state in all four).
  - **Deterministic identity** — repeated normalization yields identical
    ids; ids are content-derived (`ing_` prefix, stable shape).
  - **Deterministic relationships** — declared keys, key-segment resolution
    (`depends_on: db` → the entity named "Database"), `part_of` inversion,
    SQL foreign keys; identical across runs.
  - **Reconstruction parity** — ingested identities tombstone, cascade, and
    reconstruct with the same ids, regardless of source format.
  - **Import-export meaning preservation** — roundtrip preserves entity and
    relationship counts plus ingested metadata.
  - **Behavioral parity** — an `on_event` rule fires identically for JSON
    and YAML ingestion (same action results).
  - **Acceptance** — all nine required formats import from files without
    modification; the YAML re-ingest after JSON is *fully recognized as
    identical* (cross-format identity in action).
  - **Governance** — conflicts reported and never replaced; unresolved
    references reported, no phantom entities; preview (dry run) persists
    nothing; source format never leaks into entity data; malformed content
    normalizes gracefully; restart persistence.
  - **Python path** — dicts and objects (repr-safe projection) ingest
    server-side; a python dict and its JSON form produce identical entities.
- `python scripts/smoke_test.py` → **87/87 PASS** (Genesis contract intact).
- `python scripts/phase2_test.py` → **97/97 PASS** (Phase 2 contract intact).
- `npx tsc --noEmit` (app/) → clean; `npm run build` → passes.

## Risks

*(appended continuously)*

- **Format detection heuristics** — ambiguous content (e.g., single-column
  CSV vs plain text) resolves by deterministic precedence; callers can always
  pass an explicit format. Documented in `detect_format`.
- **SQL subset** — dump-flavoured `CREATE TABLE`/`INSERT` supported;
  dialect-specific features (COPY, stored procs) are future parsers, not
  silent misparses.
- **Event-log growth** — ingestion can create many entities at once (one
  event each); bounded by the same retention considerations recorded in the
  Phase 2 doc.

## Deferred work

*(appended continuously)*

- Future-format parsers (GraphML, RDF, JSON-LD, OpenAPI, Kubernetes,
  OpenTelemetry, agent definitions) — hooks are ready; each is one parser.
- Structure-aware diffing for conflicting identities (currently reported,
  with the resolution left to the universe's evolution machinery).
- Drag-and-drop file ingestion onto the workspace.
