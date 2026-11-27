"""AETHER semantic operation engine.

Deterministic, authoritative layer over the persistence store. Every mutation
arrives as a batch of operations ``{"id", "kind", "payload"}`` and is applied
inside a single transaction: if any operation fails, the whole batch is rolled
back and a per-op error report is returned.

Supported kinds and their exact payload shapes are documented on the
individual ``_op_*`` handlers in this module.
"""
from __future__ import annotations

import json
import re
from typing import Any, Callable

from server import config as aconfig, db, embeddings
from server.reconstruct import reconstruct as _run_reconstruct

RECORD_KEYS: tuple[str, ...] = (
    "entities",
    "relationships",
    "states",
    "evolutions",
    "lineage",
    # Rows removed by this batch. A deleted subject must be reported as a
    # deletion, never as a live row: returning the dead row in ``entities``
    # would make a canonical merge resurrect it in the client.
    "deleted",
)


class OpError(Exception):
    """A deterministic, user-facing per-operation error."""


class _Abort(Exception):
    """Internal control signal: roll back the current batch."""


def _empty_records() -> dict[str, list[dict[str, Any]]]:
    return {key: [] for key in RECORD_KEYS}


def _num(value: Any, default: float, label: str) -> float:
    if value is None:
        return float(default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OpError(f"{label} must be a number")
    return float(value)


def _text(value: Any, label: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str):
        raise OpError(f"{label} must be a string")
    value = value.strip()
    if not value and not allow_empty:
        raise OpError(f"{label} must be a non-empty string")
    return value


def _obj(value: Any, label: str) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise OpError(f"{label} must be an object")
    return dict(value)


# --------------------------------------------------------------------------- #
# row access helpers
# --------------------------------------------------------------------------- #
def _get_entity(entity_id: Any) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM entities WHERE id = ?", (str(entity_id),))
    return db.decode_row("entities", row) if row else None


def _require_entity(entity_id: Any) -> dict[str, Any]:
    entity_id = str(entity_id or "").strip()
    if not entity_id:
        raise OpError("entity id is required")
    entity = _get_entity(entity_id)
    if entity is None:
        raise OpError(f"entity not found: {entity_id}")
    return entity


def _get_relationship(rel_id: Any) -> dict[str, Any] | None:
    row = db.query_one("SELECT * FROM relationships WHERE id = ?", (str(rel_id),))
    return db.decode_row("relationships", row) if row else None


def _require_relationship(rel_id: Any) -> dict[str, Any]:
    rel_id = str(rel_id or "").strip()
    if not rel_id:
        raise OpError("relationship id is required")
    rel = _get_relationship(rel_id)
    if rel is None:
        raise OpError(f"relationship not found: {rel_id}")
    return rel


def _unique_entity_name(base: str) -> tuple[str, bool]:
    """De-duplicate ``name`` by appending `` (2)``, `` (3)``... (never fails)."""
    existing = {r["name"] for r in db.query("SELECT name FROM entities WHERE name = ?", (base,))}
    if not existing:
        return base, False
    counter = 2
    while f"{base} ({counter})" in existing:
        counter += 1
    return f"{base} ({counter})", True


def _write_state_history(
    subject_type: str,
    subject_id: str,
    from_state: str | None,
    to_state: str,
    reason: str | None,
) -> dict[str, Any]:
    row = {
        "id": db.new_id("st"),
        "subject_type": subject_type,
        "subject_id": subject_id,
        "from_state": from_state,
        "to_state": to_state,
        "reason": reason or "",
        "at": db.now(),
    }
    db.execute(
        "INSERT INTO states(id, subject_type, subject_id, from_state, to_state, reason, at) "
        "VALUES(?,?,?,?,?,?,?)",
        (row["id"], row["subject_type"], row["subject_id"], row["from_state"], row["to_state"], row["reason"], row["at"]),
    )
    return row


def _write_lineage(entity_id: str, phase: str, note: str) -> dict[str, Any]:
    row = {"id": db.new_id("ln"), "entity_id": entity_id, "phase": phase, "note": note, "at": db.now()}
    db.execute(
        "INSERT INTO lineage(id, entity_id, phase, note, at) VALUES(?,?,?,?,?)",
        (row["id"], row["entity_id"], row["phase"], row["note"], row["at"]),
    )
    return row


def _embed_records(records: dict[str, Any]) -> None:
    """Embed every entity touched by a batch — one provider call, after commit.

    Called once per applied batch rather than once per operation so a bulk
    import costs a single embedding round-trip instead of one per subject, and
    always *outside* the write transaction so the store lock is never held
    while inference runs. Embeddings are best-effort: they can never fail an
    operation.
    """
    entities = records.get("entities") or []
    if not entities:
        return
    try:
        texts = [_entity_text(entity) for entity in entities]
        vectors = embeddings.embed(texts).get("embeddings") or []
        if len(vectors) != len(entities):
            return
        now = db.now()
        with db.transaction():
            for entity, vector in zip(entities, vectors):
                db.execute(
                    "INSERT INTO embeddings(subject_id, dim, vector, text, updated_at) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(subject_id) DO UPDATE SET dim=excluded.dim, vector=excluded.vector, "
                    "text=excluded.text, updated_at=excluded.updated_at",
                    (str(entity["id"]), len(vector), db.dumps(vector), _entity_text(entity), now),
                )
    except Exception:
        pass


def _entity_text(entity: dict[str, Any]) -> str:
    return (
        f"{entity.get('name') or ''} {entity.get('type') or ''} {entity.get('purpose') or ''} "
        f"{json.dumps(entity.get('metadata') or {}, sort_keys=True, ensure_ascii=False)}"
    ).strip()


# --------------------------------------------------------------------------- #
# operation handlers: (payload, out, cfg) -> extra result fields
# --------------------------------------------------------------------------- #
def _op_create_entity(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``create_entity``: {id?, name, type?, purpose?, metadata?, state?, x?, y?, size?, shape?, color?}"""
    name = _text(payload.get("name"), "create_entity.name")
    etype = payload.get("type")
    etype = _text(etype, "create_entity.type") if etype not in (None, "") else "Node"
    purpose = "" if payload.get("purpose") is None else str(payload.get("purpose"))
    metadata = _obj(payload.get("metadata"), "create_entity.metadata")
    state = payload.get("state") or "Active"
    state = _text(state, "create_entity.state")

    entity_id = str(payload.get("id") or "").strip() or db.new_id("ent")
    if _get_entity(entity_id) is not None:
        raise OpError(f"entity id already exists: {entity_id}")

    final_name, renamed = _unique_entity_name(name)
    representation: dict[str, Any] = {
        "x": _num(payload.get("x"), 0, "create_entity.x"),
        "y": _num(payload.get("y"), 0, "create_entity.y"),
        "size": _num(payload.get("size"), 1, "create_entity.size"),
        "shape": str(payload.get("shape") or "orb"),
        "color": payload.get("color"),
        "hidden": False,
    }
    lineage = {
        "generation": 0,
        "ancestry": [],
        "origin": "user" if payload.get("id") else "genesis",
        "purpose_history": [purpose],
    }
    now = db.now()
    row: dict[str, Any] = {
        "id": entity_id,
        "name": final_name,
        "type": etype,
        "purpose": purpose,
        "state": state,
        "metadata": metadata,
        "representation": representation,
        "lineage": lineage,
        "created_at": now,
        "updated_at": now,
    }
    db.execute(
        "INSERT INTO entities(id, name, type, purpose, state, metadata, representation, lineage, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            row["id"], row["name"], row["type"], row["purpose"], row["state"],
            db.dumps(row["metadata"]), db.dumps(row["representation"]), db.dumps(row["lineage"]),
            row["created_at"], row["updated_at"],
        ),
    )
    state_row = _write_state_history("entity", entity_id, None, state, "created")
    lineage_row = _write_lineage(entity_id, "created", f"entity created: {final_name} ({etype})")
    out["entities"].append(row)
    out["states"].append(state_row)
    out["lineage"].append(lineage_row)
    result: dict[str, Any] = {"entity_id": entity_id, "name": final_name}
    if renamed:
        result["renamed"] = True
    return result


def _op_update_entity(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``update_entity``: {id, patch:{name?|type?|purpose?|metadata?|representation?}}"""
    entity = _require_entity(payload.get("id"))
    patch = payload.get("patch")
    if not isinstance(patch, dict) or not patch:
        raise OpError("update_entity requires a non-empty 'patch' object")

    if "name" in patch:
        entity["name"] = _text(patch.get("name"), "update_entity.patch.name")
    if "type" in patch:
        entity["type"] = _text(patch.get("type"), "update_entity.patch.type")
    if "purpose" in patch:
        if not isinstance(patch.get("purpose"), str):
            raise OpError("update_entity.patch.purpose must be a string")
        entity["purpose"] = patch["purpose"]
    if "metadata" in patch:
        entity["metadata"] = _obj(patch.get("metadata"), "update_entity.patch.metadata")
    if "representation" in patch:
        representation = _obj(patch.get("representation"), "update_entity.patch.representation")
        merged = dict(entity.get("representation") or {})
        merged.update(representation)
        entity["representation"] = merged

    entity["updated_at"] = db.now()
    db.execute(
        "UPDATE entities SET name=?, type=?, purpose=?, metadata=?, representation=?, updated_at=? WHERE id=?",
        (
            entity["name"], entity["type"], entity["purpose"],
            db.dumps(entity["metadata"]), db.dumps(entity["representation"]),
            entity["updated_at"], entity["id"],
        ),
    )
    out["entities"].append(entity)
    return {"entity_id": entity["id"], "changed": sorted(k for k in patch if k in ("name", "type", "purpose", "metadata", "representation"))}


def _op_delete_entity(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``delete_entity``: {id, cascade?} — identity survives as a tombstone."""
    entity = _require_entity(payload.get("id"))
    cascade = payload.get("cascade") is not False
    rel_rows = db.query(
        "SELECT * FROM relationships WHERE source = ? OR target = ?", (entity["id"], entity["id"])
    )
    relationships = [db.decode_row("relationships", r) for r in rel_rows]
    now = db.now()

    tombstone = {
        "id": db.new_id("tb"),
        "kind": "entity",
        "payload": {"entity": entity, "relationships": relationships},
        "at": now,
    }
    db.execute(
        "INSERT INTO tombstones(id, kind, payload, at) VALUES(?,?,?,?)",
        (tombstone["id"], tombstone["kind"], db.dumps(tombstone["payload"]), tombstone["at"]),
    )
    if cascade:
        db.execute("DELETE FROM relationships WHERE source = ? OR target = ?", (entity["id"], entity["id"]))
    db.execute("DELETE FROM embeddings WHERE subject_id = ?", (entity["id"],))
    db.execute("DELETE FROM entities WHERE id = ?", (entity["id"],))
    lineage_row = _write_lineage(
        entity["id"],
        "manifestation",
        "entity deleted; identity retained for reconstruction",
    )
    out["deleted"].append({"kind": "entity", "id": entity["id"]})
    for rel in relationships:
        out["deleted"].append({"kind": "relationship", "id": rel["id"]})
    out["lineage"].append(lineage_row)
    return {
        "entity_id": entity["id"],
        "cascade": cascade,
        "tombstone_id": tombstone["id"],
        "relationships_removed": len(relationships) if cascade else 0,
    }


def _op_move_entity(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``move_entity``: {id, x, y} — representation only; identity untouched."""
    entity = _require_entity(payload.get("id"))
    representation = dict(entity.get("representation") or {})
    representation["x"] = _num(payload.get("x"), 0, "move_entity.x")
    representation["y"] = _num(payload.get("y"), 0, "move_entity.y")
    entity["representation"] = representation
    entity["updated_at"] = db.now()
    db.execute(
        "UPDATE entities SET representation=?, updated_at=? WHERE id=?",
        (db.dumps(representation), entity["updated_at"], entity["id"]),
    )
    out["entities"].append(entity)
    return {"entity_id": entity["id"], "x": representation["x"], "y": representation["y"]}


def _op_set_state(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``set_state``: {subject_type, subject_id, state, reason?} — history recorded."""
    subject_type = payload.get("subject_type") or "entity"
    if subject_type not in ("entity", "relationship"):
        raise OpError("set_state.subject_type must be 'entity' or 'relationship'")
    subject_id = str(payload.get("subject_id") or "").strip()
    if not subject_id:
        raise OpError("set_state.subject_id is required")
    state = _text(payload.get("state"), "set_state.state")
    reason = payload.get("reason")
    if reason is not None and not isinstance(reason, str):
        raise OpError("set_state.reason must be a string")

    table = "entities" if subject_type == "entity" else "relationships"
    fetch = _get_entity if subject_type == "entity" else _get_relationship
    row = fetch(subject_id)
    if row is None:
        raise OpError(f"{subject_type} not found: {subject_id}")
    previous = row.get("state")
    now = db.now()
    state_row = _write_state_history(subject_type, subject_id, previous, state, reason)
    row["state"] = state
    row["updated_at"] = now
    db.execute(f"UPDATE {table} SET state=?, updated_at=? WHERE id=?", (state, now, subject_id))
    out["states"].append(state_row)
    out["entities" if subject_type == "entity" else "relationships"].append(row)
    return {"subject_id": subject_id, "previous_state": previous, "state": state}


def _validate_relationship_type(rel_type: Any, cfg: dict[str, Any]) -> str:
    rel_type = _text(rel_type, "relationship.type")
    allowed = list(cfg.get("relationship_types") or [])
    if rel_type not in allowed:
        raise OpError(
            f"invalid relationship type {rel_type!r}; allowed types: {', '.join(allowed)}"
        )
    return rel_type


def _op_create_relationship(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``create_relationship``: {id?, type, source, target, metadata?, state?, health?}"""
    rel_type = _validate_relationship_type(payload.get("type"), cfg)
    source = str(payload.get("source") or "").strip()
    target = str(payload.get("target") or "").strip()
    if not source:
        raise OpError("create_relationship.source is required")
    if not target:
        raise OpError("create_relationship.target is required")
    if source == target:
        raise OpError("create_relationship requires distinct source and target entities")
    _require_entity(source)
    _require_entity(target)

    state = payload.get("state") or "Active"
    state = _text(state, "create_relationship.state")
    metadata = _obj(payload.get("metadata"), "create_relationship.metadata")
    health = payload.get("health")
    if health is None:
        health = 1.0
    if isinstance(health, bool) or not isinstance(health, (int, float)):
        raise OpError("create_relationship.health must be a number")
    health = float(health)

    duplicate = db.query_one(
        "SELECT id FROM relationships WHERE type=? AND source=? AND target=?",
        (rel_type, source, target),
    )
    if duplicate is not None:
        raise OpError(
            f"duplicate relationship: {source} -{rel_type}-> {target} already exists "
            f"(id {duplicate['id']})"
        )

    rel_id = str(payload.get("id") or "").strip() or db.new_id("rel")
    if _get_relationship(rel_id) is not None:
        raise OpError(f"relationship id already exists: {rel_id}")

    now = db.now()
    row: dict[str, Any] = {
        "id": rel_id,
        "type": rel_type,
        "source": source,
        "target": target,
        "state": state,
        "metadata": metadata,
        "health": health,
        "created_at": now,
        "updated_at": now,
    }
    db.execute(
        "INSERT INTO relationships(id, type, source, target, state, metadata, health, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            row["id"], row["type"], row["source"], row["target"], row["state"],
            db.dumps(row["metadata"]), row["health"], row["created_at"], row["updated_at"],
        ),
    )
    state_row = _write_state_history("relationship", rel_id, None, state, "created")
    out["relationships"].append(row)
    out["states"].append(state_row)
    return {"relationship_id": rel_id, "type": rel_type, "source": source, "target": target}


def _op_update_relationship(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``update_relationship``: {id, patch:{type?|metadata?|state?|health?}}"""
    rel = _require_relationship(payload.get("id"))
    patch = payload.get("patch")
    if not isinstance(patch, dict) or not patch:
        raise OpError("update_relationship requires a non-empty 'patch' object")

    state_row = None
    if "type" in patch:
        rel["type"] = _validate_relationship_type(patch.get("type"), cfg)
    if "metadata" in patch:
        rel["metadata"] = _obj(patch.get("metadata"), "update_relationship.patch.metadata")
    if "health" in patch:
        health = patch.get("health")
        if isinstance(health, bool) or not isinstance(health, (int, float)):
            raise OpError("update_relationship.patch.health must be a number")
        rel["health"] = max(0.0, min(1.0, float(health)))
    if "state" in patch:
        new_state = _text(patch.get("state"), "update_relationship.patch.state")
        if new_state != rel.get("state"):
            state_row = _write_state_history("relationship", rel["id"], rel.get("state"), new_state, "relationship updated")
        rel["state"] = new_state

    rel["updated_at"] = db.now()
    db.execute(
        "UPDATE relationships SET type=?, state=?, metadata=?, health=?, updated_at=? WHERE id=?",
        (rel["type"], rel["state"], db.dumps(rel["metadata"]), rel["health"], rel["updated_at"], rel["id"]),
    )
    out["relationships"].append(rel)
    if state_row is not None:
        out["states"].append(state_row)
    return {"relationship_id": rel["id"], "changed": sorted(k for k in patch if k in ("type", "metadata", "state", "health"))}


def _op_delete_relationship(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``delete_relationship``: {id} — tombstoned for reconstruction."""
    rel = _require_relationship(payload.get("id"))
    now = db.now()
    tombstone = {"id": db.new_id("tb"), "kind": "relationship", "payload": {"relationship": rel}, "at": now}
    db.execute(
        "INSERT INTO tombstones(id, kind, payload, at) VALUES(?,?,?,?)",
        (tombstone["id"], tombstone["kind"], db.dumps(tombstone["payload"]), tombstone["at"]),
    )
    db.execute("DELETE FROM relationships WHERE id = ?", (rel["id"],))
    out["deleted"].append({"kind": "relationship", "id": rel["id"]})
    return {"relationship_id": rel["id"], "tombstone_id": tombstone["id"]}


_EVOLVE_KEYS = ("name", "type", "purpose", "metadata", "roles", "capabilities")


def _op_evolve_entity(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``evolve_entity``: {id, patch:{name?|type?|purpose?|metadata?|roles?|capabilities?}, note?}

    Identity is preserved: the entity id never changes, the generation counter
    increments and the change is recorded in ``evolutions``.
    """
    entity = _require_entity(payload.get("id"))
    patch = payload.get("patch")
    if not isinstance(patch, dict) or not patch:
        raise OpError("evolve_entity requires a non-empty 'patch' object")
    note = payload.get("note")
    if note is not None and not isinstance(note, str):
        raise OpError("evolve_entity.note must be a string")

    unknown = [k for k in patch if k not in _EVOLVE_KEYS]
    if unknown:
        raise OpError(
            f"evolve_entity.patch has unknown keys: {', '.join(sorted(unknown))}; "
            f"allowed: {', '.join(_EVOLVE_KEYS)}"
        )

    metadata = dict(entity.get("metadata") or {})
    diff: dict[str, Any] = {}
    identity_changed = False

    for key in ("name", "type", "purpose"):
        if key not in patch:
            continue
        if key == "purpose":
            if not isinstance(patch.get(key), str):
                raise OpError("evolve_entity.patch.purpose must be a string")
            new_value = patch[key]
        else:
            new_value = _text(patch.get(key), f"evolve_entity.patch.{key}")
        if new_value != entity.get(key):
            diff[key] = {"from": entity.get(key), "to": new_value}
            entity[key] = new_value
            identity_changed = True

    if "metadata" in patch:
        extra = _obj(patch.get("metadata"), "evolve_entity.patch.metadata")
        before_meta = dict(metadata)
        metadata.update(extra)
        diff["metadata"] = {"from": before_meta, "to": dict(metadata)}
    for key in ("roles", "capabilities"):
        if key in patch:
            value = patch[key]
            if not isinstance(value, list):
                raise OpError(f"evolve_entity.patch.{key} must be a list")
            metadata[key] = value
            diff[key] = {"to": list(value)}

    lineage = dict(entity.get("lineage") or {})
    try:
        generation = int(lineage.get("generation", 0)) + 1
    except (TypeError, ValueError):
        generation = 1
    lineage["generation"] = generation
    lineage.setdefault("ancestry", [])
    lineage.setdefault("origin", "genesis")
    history = lineage.get("purpose_history")
    if not isinstance(history, list):
        history = []
    lineage["purpose_history"] = history
    if diff.get("purpose") and (not history or history[-1] != entity["purpose"]):
        history.append(entity["purpose"])
    entity["lineage"] = lineage
    entity["metadata"] = metadata

    now = db.now()
    entity["updated_at"] = now
    db.execute(
        "UPDATE entities SET name=?, type=?, purpose=?, metadata=?, lineage=?, updated_at=? WHERE id=?",
        (
            entity["name"], entity["type"], entity["purpose"],
            db.dumps(metadata), db.dumps(lineage), now, entity["id"],
        ),
    )
    evolution_row = {
        "id": db.new_id("ev"),
        "entity_id": entity["id"],
        "generation": generation,
        "change": diff,
        "note": note if isinstance(note, str) else "",
        "at": now,
    }
    db.execute(
        "INSERT INTO evolutions(id, entity_id, generation, change, note, at) VALUES(?,?,?,?,?,?)",
        (
            evolution_row["id"], evolution_row["entity_id"], evolution_row["generation"],
            db.dumps(evolution_row["change"]), evolution_row["note"], evolution_row["at"],
        ),
    )
    out["entities"].append(entity)
    out["evolutions"].append(evolution_row)

    lineage_row = None
    if identity_changed:
        changed = ", ".join(sorted(diff))
        lineage_row = _write_lineage(
            entity["id"],
            "identity",
            f"identity evolved to generation {generation}: {changed} changed; "
            f"entity id {entity['id']} remains the same entity",
        )
        out["lineage"].append(lineage_row)

    return {
        "entity_id": entity["id"],
        "generation": generation,
        "identity_changed": identity_changed,
        "changes": sorted(diff),
    }


def _op_reconstruct(payload: dict[str, Any], out: dict[str, Any], cfg: dict[str, Any]) -> dict[str, Any]:
    """``reconstruct`` — run the Identity Reconstruction Protocol (5 phases)."""
    before = db.query_one("SELECT COALESCE(MAX(rowid), 0) AS m FROM lineage") or {"m": 0}
    report = _run_reconstruct(db)
    touched = report.pop("_touched", {"entities": [], "relationships": []})
    for entity_id in touched.get("entities", []):
        row = _get_entity(entity_id)
        if row is not None:
            out["entities"].append(row)
    for rel_id in touched.get("relationships", []):
        row = _get_relationship(rel_id)
        if row is not None:
            out["relationships"].append(row)
    for row in db.query("SELECT * FROM lineage WHERE rowid > ?", (int(before["m"]),)):
        out["lineage"].append(db.decode_row("lineage", row))
    return {"report": report}


_HANDLERS: dict[str, Callable[[dict[str, Any], dict[str, Any], dict[str, Any]], dict[str, Any]]] = {
    "create_entity": _op_create_entity,
    "update_entity": _op_update_entity,
    "delete_entity": _op_delete_entity,
    "move_entity": _op_move_entity,
    "set_state": _op_set_state,
    "create_relationship": _op_create_relationship,
    "update_relationship": _op_update_relationship,
    "delete_relationship": _op_delete_relationship,
    "evolve_entity": _op_evolve_entity,
    "reconstruct": _op_reconstruct,
}

VALID_KINDS: tuple[str, ...] = tuple(sorted(_HANDLERS))


def apply_operations(ops: list[dict[str, Any]]) -> dict[str, Any]:
    """Apply a batch of semantic operations atomically.

    Every op has the shape ``{"id": str, "kind": str, "payload": dict}``.
    The whole batch runs in one transaction: on any error the transaction is
    rolled back (no partial persistence) and the report names the failing op.

    Returns:
        ``{"ok", "applied", "revision", "error", "results": [{"id","ok","error",...}],
        "records": {"entities","relationships","states","evolutions","lineage"}}``
        where ``records`` holds full rows for every touched subject.
    """
    if not isinstance(ops, list):
        return {
            "ok": False,
            "applied": False,
            "revision": db.revision(),
            "error": "ops must be a list",
            "results": [],
            "records": _empty_records(),
        }
    if not ops:
        return {
            "ok": True,
            "applied": True,
            "revision": db.revision(),
            "error": None,
            "results": [],
            "records": _empty_records(),
        }

    cfg = aconfig.get_config()
    results: list[dict[str, Any]] = []
    records = _empty_records()
    failure: tuple[int, str] | None = None
    revision = db.revision()

    try:
        with db.transaction():
            for index, op in enumerate(ops):
                if not isinstance(op, dict):
                    failure = (index, "operation must be an object {id, kind, payload}")
                    raise _Abort()
                op_id = str(op.get("id") or "")
                kind = str(op.get("kind") or "")
                payload = op.get("payload")
                if payload is None:
                    payload = {}
                if not isinstance(payload, dict):
                    failure = (index, f"payload for kind {kind!r} must be an object")
                    raise _Abort()
                handler = _HANDLERS.get(kind)
                if handler is None:
                    failure = (
                        index,
                        f"unknown op kind {kind!r}; supported kinds: {', '.join(VALID_KINDS)}",
                    )
                    raise _Abort()
                try:
                    extra = handler(payload, records, cfg)
                except OpError as exc:
                    failure = (index, str(exc))
                    raise _Abort() from exc
                except Exception as exc:  # unexpected engine failure -> roll back batch
                    failure = (index, f"internal error in {kind}: {type(exc).__name__}: {exc}")
                    raise _Abort() from exc
                entry: dict[str, Any] = {"id": op_id, "ok": True, "error": None, "applied": True}
                if isinstance(extra, dict):
                    entry.update(extra)
                results.append(entry)
            revision = db.bump_revision()
    except _Abort:
        applied = False
        error = failure[1] if failure else "operation failed"
    else:
        applied = True
        error = None

    if not applied:
        # Report per-op status for a rolled-back batch.
        for entry in results:
            entry["applied"] = False
        index = failure[0] if failure else len(ops)
        failed_op = ops[index] if 0 <= index < len(ops) else {}
        results.append(
            {
                "id": str(failed_op.get("id") or "") if isinstance(failed_op, dict) else "",
                "ok": False,
                "error": error,
                "applied": False,
            }
        )
        for op in ops[index + 1 :]:
            results.append(
                {
                    "id": str(op.get("id") or "") if isinstance(op, dict) else "",
                    "ok": False,
                    "error": "skipped: batch rolled back",
                    "applied": False,
                }
            )
        records = _empty_records()
        revision = db.revision()

    if applied:
        # After commit and outside the write lock: one batched embed round-trip.
        _embed_records(records)

    return {
        "ok": applied,
        "applied": applied,
        "revision": revision,
        "error": error,
        "results": results,
        "records": records,
    }


# --------------------------------------------------------------------------- #
# universe queries / interchange
# --------------------------------------------------------------------------- #
def snapshot() -> dict[str, Any]:
    """Full universe payload (revision, primitives, config and all tables)."""
    cfg = aconfig.get_config()
    return {
        "revision": db.revision(),
        "primitives": list(cfg["primitives"]),
        "config": {
            "relationship_types": list(cfg["relationship_types"]),
            "states": list(cfg["states"]),
            "state_colors": dict(cfg["state_colors"]),
            "relationship_colors": dict(cfg["relationship_colors"]),
            "default_entity_types": list(cfg["default_entity_types"]),
        },
        "entities": db.table_rows("entities"),
        "relationships": db.table_rows("relationships"),
        "states": db.table_rows("states"),
        "evolutions": db.table_rows("evolutions"),
        "lineage": db.table_rows("lineage"),
    }


def reconstruct_universe() -> dict[str, Any]:
    """Run the Identity Reconstruction Protocol and return its public report."""
    report = _run_reconstruct(db)
    report.pop("_touched", None)
    return report


def _score(query_lower: str, tokens: set[str], name: str, kind: str, rest: str) -> float:
    """Deterministic 0..1 relevance score across name, type and other text."""
    name_l, kind_l, rest_l = name.lower(), kind.lower(), rest.lower()
    score = 0.0
    if query_lower in name_l:
        score += 0.6
    elif tokens and any(t in name_l for t in tokens):
        score += 0.3
    if query_lower in kind_l:
        score += 0.15
    elif tokens and any(t in kind_l for t in tokens):
        score += 0.05
    if query_lower in rest_l:
        score += 0.15
    elif tokens:
        coverage = sum(1 for t in tokens if t in rest_l) / max(1, len(tokens))
        score += 0.2 * coverage
    if name_l == query_lower:
        score += 0.25
    return min(1.0, score)


def _snippet(text: str, query_lower: str, width: int = 120) -> str:
    """Return a short excerpt centred on the first match of the query."""
    flattened = " ".join(str(text).split())
    index = flattened.lower().find(query_lower)
    if index < 0:
        index = 0
    start = max(0, index - width // 3)
    excerpt = flattened[start : start + width]
    prefix = "…" if start > 0 else ""
    suffix = "…" if start + width < len(flattened) else ""
    return f"{prefix}{excerpt}{suffix}"


def search(q: str, limit: int = 20) -> dict[str, Any]:
    """Case-insensitive substring + token search across entities and relationships.

    Scores are normalized to 0..1 (name matches outrank metadata matches).
    Ties are broken by ``score`` then ``kind`` then ``id`` for determinism.
    """
    query = str(q or "").strip()
    if not query:
        return {"query": q or "", "results": []}
    query_lower = query.lower()
    tokens = set(re.findall(r"[a-z0-9]+", query_lower))
    results: list[dict[str, Any]] = []

    entities = db.table_rows("entities")
    names: dict[str, str] = {}
    for entity in entities:
        names[str(entity.get("id"))] = str(entity.get("name") or "")
        metadata_json = db.dumps(entity.get("metadata") or {})
        rest = f"{entity.get('purpose') or ''} {metadata_json} {entity.get('state') or ''}"
        score = _score(query_lower, tokens, str(entity.get("name") or ""), str(entity.get("type") or ""), rest)
        if score <= 0.0:
            continue
        results.append(
            {
                "kind": "entity",
                "id": entity.get("id"),
                "name": entity.get("name"),
                "type": entity.get("type"),
                "score": round(score, 4),
                "snippet": _snippet(f"{entity.get('name')} {entity.get('type')} {rest}", query_lower),
            }
        )

    for rel in db.table_rows("relationships"):
        source_name = names.get(str(rel.get("source")), str(rel.get("source") or ""))
        target_name = names.get(str(rel.get("target")), str(rel.get("target") or ""))
        label = f"{source_name} {rel.get('type')} {target_name}"
        rest = f"{rel.get('type')} {db.dumps(rel.get('metadata') or {})} {source_name} {target_name} {rel.get('state') or ''}"
        score = _score(query_lower, tokens, label, str(rel.get("type") or ""), rest)
        if score <= 0.0:
            continue
        results.append(
            {
                "kind": "relationship",
                "id": rel.get("id"),
                "name": label,
                "type": rel.get("type"),
                "score": round(score, 4),
                "snippet": _snippet(rest, query_lower),
            }
        )

    results.sort(key=lambda r: (-float(r["score"]), str(r["kind"]), str(r["id"])))
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 20
    results = results[: max(1, limit)]
    return {"query": query, "results": results}


def export_universe() -> dict[str, Any]:
    """Portable snapshot of the whole universe (import-compatible)."""
    return snapshot()


def _insert_imported_entity(row: dict[str, Any]) -> None:
    entity_id = str(row.get("id") or "").strip()
    if not entity_id:
        raise ValueError("import: every entity requires an id")
    if not str(row.get("name") or "").strip():
        raise ValueError(f"import: entity {entity_id} requires a name")
    now = db.now()
    db.execute(
        "INSERT OR REPLACE INTO entities(id, name, type, purpose, state, metadata, representation, lineage, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            entity_id,
            row.get("name"),
            row.get("type") or "Node",
            row.get("purpose") if isinstance(row.get("purpose"), str) else "",
            row.get("state") or "Unknown",
            db.dumps(row.get("metadata") if isinstance(row.get("metadata"), dict) else {}),
            db.dumps(row.get("representation") if isinstance(row.get("representation"), dict) else {}),
            db.dumps(row.get("lineage") if isinstance(row.get("lineage"), dict) else {"generation": 0, "ancestry": [], "origin": "genesis", "purpose_history": []}),
            row.get("created_at") or now,
            row.get("updated_at") or now,
        ),
    )


def _insert_imported_relationship(row: dict[str, Any]) -> None:
    rel_id = str(row.get("id") or "").strip()
    if not rel_id:
        raise ValueError("import: every relationship requires an id")
    for field in ("type", "source", "target"):
        if not str(row.get(field) or "").strip():
            raise ValueError(f"import: relationship {rel_id} requires '{field}'")
    now = db.now()
    db.execute(
        "INSERT OR REPLACE INTO relationships(id, type, source, target, state, metadata, health, created_at, updated_at) "
        "VALUES(?,?,?,?,?,?,?,?,?)",
        (
            rel_id,
            row.get("type"),
            row.get("source"),
            row.get("target"),
            row.get("state") or "Active",
            db.dumps(row.get("metadata") if isinstance(row.get("metadata"), dict) else {}),
            float(row.get("health")) if isinstance(row.get("health"), (int, float)) else 1.0,
            row.get("created_at") or now,
            row.get("updated_at") or now,
        ),
    )


def _insert_imported_row(table: str, row: dict[str, Any], columns: tuple[str, ...]) -> None:
    values = []
    for column in columns:
        value = row.get(column)
        if column in ("metadata", "representation", "lineage", "change", "payload") and not isinstance(value, str):
            value = db.dumps(value if value is not None else {})
        values.append(value)
    placeholders = ",".join("?" for _ in columns)
    db.execute(f"INSERT OR REPLACE INTO {table}({', '.join(columns)}) VALUES({placeholders})", tuple(values))


def import_universe(data: dict[str, Any]) -> dict[str, Any]:
    """Validate and replace the entire universe.

    Validates that the five primitives are present, wipes every table, then
    reinserts the payload and bumps the revision with a lineage note.

    The ``tombstones`` table is *not* wiped: tombstones are the identity
    archive that lets deleted manifestations be reconstructed, and Phase 1
    guarantees that identity survives. An import replaces the working
    universe, it never erases the archive of what was deleted.

    Raises:
        ValueError: when the payload is missing primitives or malformed rows.
    """
    if not isinstance(data, dict):
        raise ValueError("import: universe must be an object")
    required = list(aconfig.get_config()["primitives"])
    primitives = data.get("primitives")
    if not isinstance(primitives, list):
        raise ValueError("import: universe is missing 'primitives'")
    missing = [p for p in required if p not in primitives]
    if missing:
        raise ValueError(f"import: universe is missing primitives: {', '.join(missing)}")

    entities = data.get("entities") or []
    relationships = data.get("relationships") or []
    states = data.get("states") or []
    evolutions = data.get("evolutions") or []
    lineage = data.get("lineage") or []
    for label, rows in (
        ("entities", entities),
        ("relationships", relationships),
        ("states", states),
        ("evolutions", evolutions),
        ("lineage", lineage),
    ):
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            raise ValueError(f"import: '{label}' must be a list of objects")

    entity_ids = set()
    for row in entities:
        if not str(row.get("id") or "").strip() or not str(row.get("name") or "").strip():
            raise ValueError("import: every entity requires an id and a name")
        entity_ids.add(str(row["id"]))
    for row in relationships:
        for field in ("id", "type", "source", "target"):
            if not str(row.get(field) or "").strip():
                raise ValueError(f"import: every relationship requires '{field}'")
        for endpoint in ("source", "target"):
            if str(row[endpoint]) not in entity_ids:
                raise ValueError(
                    f"import: relationship {row['id']} references unknown entity {row[endpoint]}"
                )

    with db.transaction():
        for table in ("embeddings", "lineage", "evolutions", "states", "relationships", "entities"):
            db.execute(f"DELETE FROM {table}")
        for row in entities:
            _insert_imported_entity(row)
        for row in relationships:
            _insert_imported_relationship(row)
        for row in states:
            _insert_imported_row("states", row, ("id", "subject_type", "subject_id", "from_state", "to_state", "reason", "at"))
        for row in evolutions:
            _insert_imported_row("evolutions", row, ("id", "entity_id", "generation", "change", "note", "at"))
        for row in lineage:
            _insert_imported_row("lineage", row, ("id", "entity_id", "phase", "note", "at"))
        _write_lineage(
            "",
            "created",
            f"universe imported: {len(entities)} entities, {len(relationships)} relationships, "
            f"{len(lineage)} lineage records",
        )
        revision = db.bump_revision()

    return {"ok": True, "revision": revision}
