# Phase 2.1 — Universal Semantic Ingestion

<26112718>

**Epoch:** Universal Ingestion (Epoch 03 in `EPOCH_SUMMARY.md`)
**Branch of authority:** `phase-2-behavioral-relationships`
**Genesis baseline:** `v0.1.0-genesis` (frozen — never rewritten)
**Implementation commit:** `dd42b27` (Phase 2.1 Universal Semantic Ingestion)
**Status:** COMPLETE — validated, no Genesis regressions

---

## 1. Mission

*"The format is not the identity."*

AETHER must not require external systems to conform to a specific data
representation. Input format is a manifestation layer; semantic meaning is
the authoritative layer. Just as manifestations may change while identities
persist, data formats may vary while semantic meaning remains constant. The
universe understands the meaning, not the container.

## 2. Architectural Motivation

Before Phase 2.1, AETHER accepted a constrained set of structured
representations (JSON universe bundles). This violated the broader objective
of a semantic universe: a universe that only understands one container is a
universe that mistakes the container for the content. Requiring external
systems to conform to AETHER's internal representation would have repeated —
at the data layer — the exact mistake Genesis abolished at the rendering
layer: treating a manifestation as the thing itself.

Therefore ingestion was built as normalization, not translation-between-peers:
every format reduces to one format-independent intermediate representation,
and only the canonical structure is ever given semantic meaning.

## 3. Canonical Pipeline

Implemented in `server/ingest.py`, exactly as directed:

```
External Source
       ↓
Parser                (JSON · NDJSON · YAML · TOML · XML · CSV · Markdown ·
       ↓               plain text · SQL export · Python dicts/objects)
Normalizer            (format-independent node tree → Canonical Record)
       ↓
Canonical AETHER Record   (Identity · Relationships · State · Evolution · Persistence)
       ↓
Identity Assignment   (ing_<sha1(path, name, type)[:12]> — deterministic)
       ↓
Relationship Discovery (structural Contains · declared reference keys · SQL foreign keys)
       ↓
Persistence           (the standard operation engine — one transaction, all-or-nothing)
       ↓
Behavioral Processing (events, state history, lineage, automation — identical for ingested data)
       ↓
Semantic Universe
```

No ingestion path bypasses normalization. No semantic logic depends on
source format. The source format is recorded in the ingestion *report*,
never in entity data.

## 4. Proof Obtained

The same information expressed in four formats:

- **JSON** — `{"team": {"name": "Platform Core", "member": [{"name": "alice", ...}]}}`
- **YAML** — the same document in YAML block style
- **TOML** — `[team]` + `[[team.member]]` arrays
- **XML** — `<team><name>Platform Core</name><member>...</member></team>`

produced **identical**:

- **Entities** — the same three identities (`Platform Core`, `alice`, `bob`)
  with the same deterministic ids (`ing_a467238ec0c9`, `ing_bd53cec91479`,
  `ing_4c61d2f92849`)
- **Relationships** — the same `Contains` edges between the same ids
- **State** — `state: Healthy` consumed as entity state in all four formats
- **Identity** — re-ingesting the YAML form after the JSON form was a no-op:
  the universe recognized them as the same identities and created nothing

This is the formal proof of the mission statement: representation varied,
semantic reality did not.

## 5. Validation Evidence

`python scripts/ingest_test.py` → **50/50 PASS**

Every validation requirement of the directive was proven against the live API:

| Requirement | Result |
|---|---|
| Format A and Format B describing identical information create identical semantic entities | PASS (JSON/YAML/TOML/XML) |
| Identity assignment remains deterministic | PASS (content-derived ids, stable across runs) |
| Relationships remain deterministic | PASS (declared keys, inversions, SQL foreign keys) |
| Reconstruction functions identically regardless of source format | PASS (ingested identities tombstone → restore with same ids) |
| Import-export cycle preserves meaning | PASS (counts + metadata preserved) |
| Behavioral systems function identically regardless of originating format | PASS (automation fired identically for JSON and YAML) |
| All required formats import without modification | PASS (9/9 acceptance gates) |

Supporting evidence, all green in the same verification pass:
`scripts/smoke_test.py` 87/87 (Genesis intact) · `scripts/phase2_test.py`
97/97 (Phase 2 intact) · `npx tsc --noEmit` clean · `npm run build` passing.

## 6. Governance Proof

**Format-independent semantic reality achieved.**

- Identity never replaced: conflicting content for an existing identity is
  reported and skipped — never overwritten.
- No phantom entities: unresolved references are reported, never invented.
- No format leakage: entity data carries no trace of the source format.
- Preview is pure: dry-run ingestion persists nothing and moves no revision.
- Graceful degradation: content that fails every structured parse normalizes
  as a text document; parser failures surface as HTTP 400, never 500, never
  a partial write.
- Future formats (GraphML, RDF, JSON-LD, OpenAPI, Kubernetes,
  OpenTelemetry, agent definitions) require exactly one parser each —
  identity assignment, relationship discovery, persistence, and behavior
  are untouched by format growth.

Architectural decisions DI-1 through DI-7 are recorded in
`PHASE_2_1_UNIVERSAL_INGESTION.md` (branch of authority).

## 7. Historical Significance

**Identity survives representation.**

Genesis proved a semantic universe can exist. Phase 2 proved it can behave.
Phase 2.1 proved that its recognition of reality is independent of how that
reality is expressed. An entity created from a CSV row, a YAML mapping, or a
SQL export row is not a "CSV entity" or a "YAML entity" — it is an entity,
with the same identity it would have had from any other container.

With this, the container has been fully dethroned: representations may
change (rendering, format, infrastructure) while identity, meaning, and
history persist. This is the same law that governs reconstruction —
now proven to extend across the boundary of the universe itself.
