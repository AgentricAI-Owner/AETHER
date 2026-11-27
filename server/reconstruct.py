"""Identity Reconstruction Protocol.

Five strictly ordered phases — identity, relationships, knowledge,
manifestation, validated — that restore a universe from whatever survives.
The operating assumption of AETHER is that *manifestations are replaceable
while entities persist*: deletion writes a tombstone, and reconstruction
brings identity back from it.

Reconstruction never silently destroys data: nothing is deleted, every problem
found is reported in ``issues``, every repair is counted in ``recovered``, and
each phase appends ``lineage`` rows bearing its phase name. Running the
protocol twice yields the same universe (idempotent).
"""
from __future__ import annotations

import json
import math
from typing import Any, Iterable

from server import db, embeddings

PHASES: tuple[str, ...] = ("identity", "relationships", "knowledge", "manifestation", "validated")
GOLDEN_ANGLE_DEG = 137.50776405003785


# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _store(dbm: Any) -> Any:
    """Return the provided db module (or the import-time default)."""
    return dbm if dbm is not None and hasattr(dbm, "transaction") else db


def _lineage(dbm: Any, entity_id: str, phase: str, note: str) -> dict[str, Any]:
    """Append a lineage row for ``phase`` and return it decoded."""
    row = {
        "id": dbm.new_id("ln"),
        "entity_id": entity_id,
        "phase": phase,
        "note": note,
        "at": dbm.now(),
    }
    dbm.execute(
        "INSERT INTO lineage(id, entity_id, phase, note, at) VALUES(?,?,?,?,?)",
        (row["id"], row["entity_id"], row["phase"], row["note"], row["at"]),
    )
    return row


def _entities(dbm: Any) -> list[dict[str, Any]]:
    rows = dbm.query("SELECT * FROM entities ORDER BY rowid")
    return [dbm.decode_row("entities", r) for r in rows]


def _relationships(dbm: Any) -> list[dict[str, Any]]:
    rows = dbm.query("SELECT * FROM relationships ORDER BY rowid")
    return [dbm.decode_row("relationships", r) for r in rows]


def _tombstones(dbm: Any) -> list[dict[str, Any]]:
    rows = dbm.query("SELECT * FROM tombstones ORDER BY rowid")
    return [dbm.decode_row("tombstones", r) for r in rows]


def _entity_text(entity: dict[str, Any]) -> str:
    """Canonical searchable text for an entity (also used for embeddings)."""
    metadata = entity.get("metadata") or {}
    return (
        f"{entity.get('name') or ''} {entity.get('type') or ''} {entity.get('purpose') or ''} "
        f"{json.dumps(metadata, sort_keys=True, ensure_ascii=False)}"
    ).strip()


def _write_entity(dbm: Any, entity: dict[str, Any]) -> None:
    dbm.execute(
        "INSERT OR REPLACE INTO entities"
        "(id, name, type, purpose, state, metadata, representation, lineage, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            entity["id"],
            entity.get("name"),
            entity.get("type"),
            entity.get("purpose"),
            entity.get("state"),
            dbm.dumps(entity.get("metadata") or {}),
            dbm.dumps(entity.get("representation") or {}),
            dbm.dumps(entity.get("lineage") or {}),
            entity.get("created_at"),
            entity.get("updated_at"),
        ),
    )


def _write_relationship(dbm: Any, rel: dict[str, Any]) -> None:
    dbm.execute(
        "INSERT OR REPLACE INTO relationships"
        "(id, type, source, target, state, metadata, health, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            rel["id"],
            rel.get("type"),
            rel.get("source"),
            rel.get("target"),
            rel.get("state"),
            dbm.dumps(rel.get("metadata") or {}),
            rel.get("health"),
            rel.get("created_at"),
            rel.get("updated_at"),
        ),
    )


def _unique_name(existing: Iterable[str], base: str) -> str:
    """Return ``base`` or ``base (n)`` such that the name is unused."""
    taken = set(existing)
    if base not in taken:
        return base
    counter = 2
    while f"{base} ({counter})" in taken:
        counter += 1
    return f"{base} ({counter})"


def _write_binding(dbm: Any, binding: dict[str, Any]) -> None:
    dbm.execute(
        "INSERT OR REPLACE INTO bindings"
        "(id, entity_id, kind, identifier, state, metadata, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (
            binding["id"],
            binding.get("entity_id"),
            binding.get("kind"),
            binding.get("identifier"),
            binding.get("state"),
            dbm.dumps(binding.get("metadata") or {}),
            binding.get("created_at"),
            binding.get("updated_at"),
        ),
    )


def _write_memory(dbm: Any, memory: dict[str, Any]) -> None:
    dbm.execute(
        "INSERT OR REPLACE INTO agent_memory(id, agent_id, kind, content, metadata, at) "
        "VALUES(?,?,?,?,?,?)",
        (
            memory["id"],
            memory.get("agent_id"),
            memory.get("kind"),
            memory.get("content"),
            dbm.dumps(memory.get("metadata") or {}),
            memory.get("at"),
        ),
    )


# --------------------------------------------------------------------------- #
# phases
# --------------------------------------------------------------------------- #
def _phase_identity(dbm: Any, ctx: dict[str, Any]) -> tuple[int, list[str]]:
    """Phase 1 — restore names, types, purposes and lineage; heal duplicates."""
    issues: list[str] = []
    recovered = 0
    # Map by the *payload identity* id (tombstone row ids are unrelated).
    tomb_by_id: dict[str, dict[str, Any]] = {}
    for t in _tombstones(dbm):
        payload_entity = (t.get("payload") or {}).get("entity")
        if t.get("kind") == "entity" and isinstance(payload_entity, dict) and payload_entity.get("id"):
            tomb_by_id[str(payload_entity["id"])] = payload_entity

    rows = _entities(dbm)
    now = dbm.now()
    seen_names: dict[str, str] = {}
    for entity in rows:
        healed = False
        tomb = tomb_by_id.get(entity["id"])
        name = (entity.get("name") or "").strip()
        if not name and tomb:
            name = (tomb.get("name") or "").strip()
            if name:
                entity["name"] = name
                healed = True

        etype = (entity.get("type") or "").strip()
        if not etype and tomb:
            entity["type"] = tomb.get("type") or ""
            healed = True
        if not entity.get("type"):
            entity["type"] = "Node"
            healed = True

        if entity.get("purpose") in (None, "") and tomb and tomb.get("purpose"):
            entity["purpose"] = tomb.get("purpose")
            healed = True
        if entity.get("purpose") is None:
            entity["purpose"] = ""
            healed = True

        if not isinstance(entity.get("metadata"), dict) and tomb and isinstance(tomb.get("metadata"), dict):
            entity["metadata"] = tomb["metadata"]
            healed = True
        if not isinstance(entity.get("metadata"), dict):
            entity["metadata"] = {}
            healed = True

        if not isinstance(entity.get("representation"), dict):
            entity["representation"] = {"x": 0, "y": 0, "size": 1, "shape": "orb", "color": None, "hidden": False}
            healed = True

        lineage = entity.get("lineage")
        if not isinstance(lineage, dict):
            lineage = {"generation": 0, "ancestry": [], "origin": "genesis", "purpose_history": []}
            healed = True
        try:
            generation = int(lineage.get("generation", 0))
        except (TypeError, ValueError):
            generation = 0
            healed = True
        lineage["generation"] = generation
        lineage.setdefault("ancestry", [])
        lineage.setdefault("origin", "genesis")
        history = lineage.get("purpose_history")
        if not isinstance(history, list):
            history = []
            healed = True
        if not history and entity.get("purpose"):
            history = [entity["purpose"]]
            healed = True
        lineage["purpose_history"] = history
        entity["lineage"] = lineage

        if not name:
            name = entity["id"]
            entity["name"] = name
            healed = True
            issues.append(f"entity {entity['id']}: no recoverable name; derived from id")

        if name in seen_names:
            fixed = _unique_name(list(seen_names), name)
            issues.append(f"entity {entity['id']}: duplicate name {name!r} healed to {fixed!r}")
            entity["name"] = fixed
            name = fixed
            healed = True
        seen_names[name] = entity["id"]

        if not entity.get("created_at"):
            entity["created_at"] = now
            healed = True
        entity["updated_at"] = now if healed else (entity.get("updated_at") or now)

        if healed:
            _write_entity(dbm, entity)
            ctx["touched"]["entities"].add(entity["id"])
            recovered += 1
    return recovered, issues


def _phase_relationships(dbm: Any, ctx: dict[str, Any]) -> tuple[int, list[str]]:
    """Phase 2 — every relationship keeps both endpoints; restore tombstoned ones."""
    issues: list[str] = []
    recovered = 0
    tomb_by_id: dict[str, dict[str, Any]] = {}
    for t in _tombstones(dbm):
        payload_entity = (t.get("payload") or {}).get("entity")
        if t.get("kind") == "entity" and isinstance(payload_entity, dict) and payload_entity.get("id"):
            tomb_by_id[str(payload_entity["id"])] = payload_entity
    live = {e["id"]: e for e in _entities(dbm)}

    def ensure(endpoint_id: str | None, rel_id: str) -> bool:
        nonlocal recovered
        if not endpoint_id:
            issues.append(f"relationship {rel_id}: missing endpoint reference")
            return False
        if endpoint_id in live:
            return True
        tomb = tomb_by_id.get(endpoint_id)
        if isinstance(tomb, dict) and tomb.get("id"):
            _write_entity(dbm, tomb)
            live[endpoint_id] = tomb
            ctx["touched"]["entities"].add(endpoint_id)
            recovered += 1
            return True
        issues.append(f"relationship {rel_id}: endpoint {endpoint_id} is gone and no tombstone exists")
        return False

    for rel in _relationships(dbm):
        source_ok = ensure(rel.get("source"), rel["id"])
        target_ok = ensure(rel.get("target"), rel["id"])
        if source_ok and target_ok and rel.get("source") == rel.get("target"):
            issues.append(f"relationship {rel['id']}: self-referential endpoint {rel.get('source')}")
        updated = False
        if not isinstance(rel.get("metadata"), dict):
            rel["metadata"] = {}
            updated = True
        if rel.get("state") in (None, ""):
            rel["state"] = "Active"
            updated = True
        if rel.get("health") is None:
            rel["health"] = 1.0
            updated = True
        if updated:
            _write_relationship(dbm, rel)
            ctx["touched"]["relationships"].add(rel["id"])
            recovered += 1
    return recovered, issues


def _phase_knowledge(dbm: Any, ctx: dict[str, Any]) -> tuple[int, list[str]]:
    """Phase 3 — recover metadata, roles, capabilities, embeddings, purpose history."""
    issues: list[str] = []
    recovered = 0
    for entity in _entities(dbm):
        metadata = entity.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
            entity["metadata"] = metadata
        updated = False
        for key in ("roles", "capabilities"):
            value = metadata.get(key)
            if value is None:
                metadata[key] = []
                updated = True
            elif not isinstance(value, list):
                metadata[key] = [value]
                updated = True

        lineage = entity.get("lineage")
        if not isinstance(lineage, dict):
            lineage = {"generation": 0, "ancestry": [], "origin": "genesis", "purpose_history": []}
            entity["lineage"] = lineage
            updated = True
        history = lineage.get("purpose_history")
        if not isinstance(history, list):
            history = []
            lineage["purpose_history"] = history
            updated = True
        if entity.get("purpose") and entity["purpose"] not in history:
            history.append(entity["purpose"])
            updated = True

        if updated:
            _write_entity(dbm, entity)
            ctx["touched"]["entities"].add(entity["id"])
            recovered += 1

        existing = dbm.query_one("SELECT subject_id FROM embeddings WHERE subject_id = ?", (entity["id"],))
        if not existing:
            try:
                result = embeddings.embed([_entity_text(entity)])
                embeddings.upsert_embedding(entity["id"], result["embeddings"][0], _entity_text(entity))
                recovered += 1
            except Exception as exc:  # embedding loss must never abort reconstruction
                issues.append(f"entity {entity['id']}: embedding regeneration failed ({exc})")
    return recovered, issues


def _phase_manifestation(dbm: Any, ctx: dict[str, Any]) -> tuple[int, list[str]]:
    """Phase 4 — restore still-tombstoned entities and rebuild missing positions."""
    issues: list[str] = []
    recovered = 0
    now = dbm.now()
    live = {e["id"] for e in _entities(dbm)}

    rel_by_id = {r["id"]: r for r in _relationships(dbm)}
    for tomb in _tombstones(dbm):
        payload = tomb.get("payload") or {}
        entity = payload.get("entity")
        if tomb.get("kind") != "entity" or not isinstance(entity, dict):
            continue
        entity_id = entity.get("id")
        if not entity_id or entity_id in live:
            continue
        entity.setdefault("created_at", tomb.get("at") or now)
        entity["updated_at"] = now
        _write_entity(dbm, entity)
        live.add(entity_id)
        ctx["touched"]["entities"].add(entity_id)
        recovered += 1
        # Restore relationships that were swept away with the entity.
        for rel in payload.get("relationships") or []:
            if not isinstance(rel, dict) or not rel.get("id") or rel["id"] in rel_by_id:
                continue
            if rel.get("source") in live and rel.get("target") in live:
                _write_relationship(dbm, rel)
                rel_by_id[rel["id"]] = rel
                ctx["touched"]["relationships"].add(rel["id"])
                recovered += 1
        # Phase 2 (P2.7/P2.3): bindings and agent memory are manifestations
        # archived with the tombstone — restore them with their identity.
        for binding in payload.get("bindings") or []:
            if not isinstance(binding, dict) or not binding.get("id"):
                continue
            exists = dbm.query_one("SELECT id FROM bindings WHERE id = ?", (binding["id"],))
            if exists is None:
                _write_binding(dbm, binding)
                recovered += 1
        for memory in payload.get("agent_memory") or []:
            if not isinstance(memory, dict) or not memory.get("id"):
                continue
            exists = dbm.query_one("SELECT id FROM agent_memory WHERE id = ?", (memory["id"],))
            if exists is None:
                _write_memory(dbm, memory)
                recovered += 1

    entities = _entities(dbm)
    for index, entity in enumerate(entities):
        representation = entity.get("representation")
        if not isinstance(representation, dict):
            representation = {}
        x, y = representation.get("x"), representation.get("y")
        needs_position = not isinstance(x, (int, float)) or not isinstance(y, (int, float))
        defaults_missing = False
        for key, value in (("size", 1), ("shape", "orb"), ("color", None), ("hidden", False)):
            if key not in representation:
                representation[key] = value
                defaults_missing = True
        if needs_position:
            angle = math.radians(GOLDEN_ANGLE_DEG * index)
            radius = 140.0 * math.sqrt(index + 1)
            representation["x"] = round(math.cos(angle) * radius, 2)
            representation["y"] = round(math.sin(angle) * radius, 2)
            defaults_missing = True
        if defaults_missing:
            entity["representation"] = representation
            entity["updated_at"] = now
            _write_entity(dbm, entity)
            ctx["touched"]["entities"].add(entity["id"])
            recovered += 1
    return recovered, issues


def _phase_validated(dbm: Any, ctx: dict[str, Any]) -> tuple[int, list[str]]:
    """Phase 5 — verify identity continuity for every surviving entity.

    Phase 2 extension: also verify that behavioral references resolve —
    bindings and agent memory must point at live identities; messages and
    observations are history, so a missing endpoint is reported as an issue
    only when it is not recoverable from a tombstone.
    """
    issues: list[str] = []
    verified = 0
    entities = _entities(dbm)
    if not entities:
        issues.append("universe contains no entities")
    entity_ids = {e.get("id") for e in entities}
    # Ids recoverable from entity tombstones (payload identity, not row id).
    tomb_ids: set[Any] = set()
    for t in _tombstones(dbm):
        payload_entity = (t.get("payload") or {}).get("entity")
        if t.get("kind") == "entity" and isinstance(payload_entity, dict) and payload_entity.get("id"):
            tomb_ids.add(payload_entity["id"])

    for entity in entities:
        entity_id = entity.get("id")
        found: list[str] = []
        if not isinstance(entity_id, str) or not entity_id:
            issues.append("entity with missing id cannot be verified")
            continue
        if not isinstance(entity.get("name"), str) or not entity["name"].strip():
            found.append(f"{entity_id}: name missing")
        if not isinstance(entity.get("purpose"), str):
            found.append(f"{entity_id}: purpose missing")
        lineage = entity.get("lineage")
        if not isinstance(lineage, dict) or not isinstance(lineage.get("generation"), int):
            found.append(f"{entity_id}: lineage.generation missing")
        if found:
            issues.extend(found)
        else:
            verified += 1

    # Phase 2 (P2.7/P2.3): manifestations must belong to live identities.
    for row in dbm.query("SELECT id, entity_id FROM bindings ORDER BY rowid"):
        owner = row["entity_id"]
        if owner not in entity_ids:
            issues.append(f"binding {row['id']}: entity {owner} is not alive and not tombstoned"
                          if owner not in tomb_ids else
                          f"binding {row['id']}: entity {owner} exists only as a tombstone")
    for row in dbm.query("SELECT id, agent_id FROM agent_memory ORDER BY rowid"):
        owner = row["agent_id"]
        if owner not in entity_ids:
            issues.append(f"agent_memory {row['id']}: agent {owner} is not alive"
                          + ("" if owner in tomb_ids else " and not tombstoned"))

    # Phase 2 (P2.5/P2.6): communication history survives identity deletion;
    # report only endpoints that cannot be recovered at all.
    for row in dbm.query("SELECT id, from_agent, to_agent FROM messages ORDER BY rowid"):
        for side in ("from_agent", "to_agent"):
            endpoint = row[side]
            if endpoint not in entity_ids and endpoint not in tomb_ids:
                issues.append(f"message {row['id']}: {side} {endpoint} is unrecoverable")
    for row in dbm.query("SELECT id, observer_id, observed_id FROM observations ORDER BY rowid"):
        for side in ("observer_id", "observed_id"):
            endpoint = row[side]
            if endpoint not in entity_ids and endpoint not in tomb_ids:
                issues.append(f"observation {row['id']}: {side} {endpoint} is unrecoverable")
    return verified, issues


_PHASE_IMPL = {
    "identity": _phase_identity,
    "relationships": _phase_relationships,
    "knowledge": _phase_knowledge,
    "manifestation": _phase_manifestation,
    "validated": _phase_validated,
}


# --------------------------------------------------------------------------- #
# protocol entry point
# --------------------------------------------------------------------------- #
def reconstruct(db_module: Any = None) -> dict[str, Any]:
    """Run the Identity Reconstruction Protocol.

    Args:
        db_module: The persistence module (``server.db``); defaults to it.

    Returns:
        ``{"ok": bool, "phases": [{"phase", "ok", "recovered", "issues"}],
        "identity_continuity": bool, "summary": str}``
        A private ``_touched`` key (entity/relationship ids written) is added
        for :mod:`server.engine` and stripped before the report leaves it.
    """
    dbm = _store(db_module)
    ctx: dict[str, Any] = {"touched": {"entities": set(), "relationships": set()}}
    phases: list[dict[str, Any]] = []

    with dbm.transaction():
        for phase in PHASES:
            fn = _PHASE_IMPL[phase]
            recovered, issues = fn(dbm, ctx)
            phases.append(
                {
                    "phase": phase,
                    "ok": not issues,
                    "recovered": int(recovered),
                    "issues": [str(i) for i in issues],
                }
            )
            note = (
                f"{phase}: recovered={recovered} issues={len(issues)} "
                + ("; ".join(issues) if issues else "no issues")
            )
            _lineage(dbm, "", phase, note)

    validated_ok = all(p["ok"] for p in phases if p["phase"] == "validated")
    identity_continuity = all(p["ok"] for p in phases) and validated_ok
    total_recovered = sum(p["recovered"] for p in phases)
    total_issues = sum(len(p["issues"]) for p in phases)
    summary = (
        f"{len(phases)} phases complete; recovered={total_recovered}; issues={total_issues}; "
        + ("identity continuity verified" if identity_continuity else "identity continuity NOT verified")
    )
    report: dict[str, Any] = {
        "ok": identity_continuity,
        "phases": phases,
        "identity_continuity": identity_continuity,
        "summary": summary,
        "_touched": {
            "entities": sorted(ctx["touched"]["entities"]),
            "relationships": sorted(ctx["touched"]["relationships"]),
        },
    }
    return report
