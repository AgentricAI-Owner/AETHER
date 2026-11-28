# AETHER — Epoch Summary

<26112718>

> The high-level lineage overview: what each epoch of AETHER proved, and the
> evidence that fixes it. Each epoch extends the previous one — nothing is
> ever replaced. Details live in `HISTORY.md`, `TIMELINE.md` and
> `MILESTONES.md`; this document is the spine.

---

## Epoch 01 — Genesis

**A semantic universe can exist.**

Five immutable primitives — Identity, Relationship, State, Evolution,
Persistence — were formalized into a working semantic universe: entities with
unbreakable identity, first-class relationships, recorded state history,
evolution without replacement, and persistence that survives process death.
The Identity Reconstruction Protocol proves that manifestations may be lost
while identities are restored from tombstones. Validated at 87/87 (Genesis
smoke), frozen as `v0.1.0-genesis` and released as the permanent historical
origin.

**Reference:** `v0.1.0-genesis` · `GENESIS_CHARTER.md` · `GENESIS_RELEASE.md` ·
`scripts/smoke_test.py` 87/87

---

## Epoch 02 — Behavioral Systems

**A semantic universe can behave.**

The universe gained the capacity to act without sacrificing any Genesis
guarantee: events became first-class persisted records carrying
post-mutation state; relationships gained lifecycle, evolution, and
declarative behavior (state propagation across Active behavior-enabled
links); agents emerged as entities with memory, communication, and health
states that influence behavior; observations became subscription-gated
history; infrastructure bindings became manifestations archived with their
identities; and semantic automation evaluates deterministically — one pass
per batch, id-ordered, auditable, pre-pass snapshot semantics. Time
navigation derives any past revision from the event log, read-only: viewing
history never alters history.

**Reference:** commit `5249b8a` · `scripts/phase2_test.py` 97/97 ·
`PHASE_2_BEHAVIORAL_RELATIONSHIPS.md`

---

## Epoch 03 — Universal Ingestion

**A semantic universe can recognize semantic reality independent of
representation.**

The boundary of the universe was opened to the world's formats. JSON, NDJSON,
YAML, TOML, XML, CSV, Markdown, plain text, SQL exports, and Python values
normalize into one Canonical AETHER Record; identity is assigned
deterministically from normalized structure; relationships are discovered by
fixed rules; persistence and behavior run through the standard engine.
Identical information in different formats produces identical semantic
entities — proven across JSON/YAML/TOML/XML — and no ingestion path bypasses
normalization. Identity never replaced; unresolved references never
invented; the source format never leaks into semantics.

**Reference:** commit `dd42b27` · `scripts/ingest_test.py` 50/50 ·
`history/PHASE_2_1_UNIVERSAL_SEMANTIC_INGESTION.md`

---

## The through-line

Existence → Behavior → Recognition. Each epoch is the previous one plus a
new capacity, with every earlier contract re-verified in the same pass
(Genesis 87/87 held throughout). The next epoch, whatever it is, must extend
this one — never replace it — and will be recorded here with a `<YYMMddhh>`
timestamp header per the Historical Record Convention.
