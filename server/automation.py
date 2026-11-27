"""AETHER semantic automation (Phase 2, P2.8).

Deterministic rule evaluation that runs inside the same transaction as the
batch that triggered it (D-5):

* One pass per applied batch, after the batch's operations have run.
* Rules fire at most once per pass, ordered by rule id.
* Actions execute in their listed order; a failing action is recorded, never
  silently dropped, and never aborts the user's batch.
* Every firing writes an ``AutomationExecuted`` event containing the rule id,
  the trigger that matched, the bound subject, and each action's result —
  fully auditable and replayable.

Trigger kinds
``on_event``  fire when this batch emitted a matching event
              (``event`` required; optional ``subject_type``, ``state``).
``state_is``  fire when a ``StateChanged`` event in this batch moved a
              matching subject *into* ``state`` — or when evaluation is
              forced (``evaluate_rules`` op), against current state.

Action kinds: ``set_state``, ``notify_observer``, ``reconstruct``,
``create_lineage``, ``send_message``. String values equal to ``"$subject"``
are replaced with the trigger's bound subject id.
"""
from __future__ import annotations

from typing import Any

from server import db
from server import engine as _engine  # safe: engine imports this module lazily


def _substitute(value: Any, subject: str | None) -> Any:
    """Replace ``"$subject"`` placeholders deep inside an action payload."""
    if value == "$subject":
        return subject
    if isinstance(value, dict):
        return {k: _substitute(v, subject) for k, v in value.items()}
    if isinstance(value, list):
        return [_substitute(v, subject) for v in value]
    return value


def _trigger_matches(
    trigger: dict[str, Any],
    batch_events: list[dict[str, Any]],
    force: bool,
    state_snapshot: dict[str, dict[str, str]] | None = None,
) -> tuple[bool, str | None, str | None]:
    """Return ``(matched, bound_subject, reason)`` for one rule trigger.

    ``state_snapshot`` (``{"entities": {id: state}, "relationships": {id: state}}``)
    is the pre-pass universe state; forced ``state_is`` matching uses it so that
    every rule in the pass evaluates the *same* starting condition — actions
    taken by earlier rules in the pass never change later rules' matching.
    """
    kind = trigger.get("kind")

    if kind == "on_event":
        wanted = str(trigger.get("event") or "")
        subject_type = trigger.get("subject_type")
        wanted_state = trigger.get("state")
        for event in batch_events:
            if event.get("kind") != wanted:
                continue
            if subject_type not in (None, "any") and event.get("subject_type") != subject_type:
                continue
            data = event.get("data") or {}
            if wanted_state is not None:
                if event.get("kind") == "StateChanged":
                    if data.get("to") != wanted_state:
                        continue
                else:
                    row = data.get("row") or {}
                    if row.get("state") != wanted_state:
                        continue
            return True, str(event.get("subject_id") or "") or None, f"event {wanted}"
        return False, None, None

    if kind == "state_is":
        wanted_state = str(trigger.get("state") or "")
        subject_type = trigger.get("subject_type", "entity")
        # Event-driven: this batch moved a matching subject into the state.
        for event in batch_events:
            if event.get("kind") != "StateChanged":
                continue
            if subject_type != "any" and event.get("subject_type") != subject_type:
                continue
            data = event.get("data") or {}
            if data.get("to") == wanted_state:
                return True, str(event.get("subject_id") or ""), f"entered state {wanted_state}"
        # Forced evaluation: first subject in the state per the *pre-pass*
        # snapshot (id order) — deterministic regardless of earlier actions.
        if force:
            table = {"entity": "entities", "relationship": "relationships"}.get(subject_type, "entities")
            snapshot = (state_snapshot or {}).get(table) or {}
            for subject_id in sorted(snapshot):
                if snapshot[subject_id] == wanted_state:
                    return True, subject_id, f"forced: currently {wanted_state}"
        return False, None, None

    return False, None, None


def _run_action(action: dict[str, Any], records: dict[str, Any], cfg: dict[str, Any], subject: str | None) -> dict[str, Any]:
    """Execute one rule action; failures are returned, never raised."""
    kind = str(action.get("kind"))
    try:
        payload = _substitute({k: v for k, v in action.items() if k != "kind"}, subject)
        if kind == "set_state":
            result = _engine._op_set_state(payload, records, cfg)
            return {"kind": kind, "ok": True, "result": result}
        if kind == "notify_observer":
            observed_id = str(payload.get("subject_id") or subject or "").strip()
            if not observed_id:
                raise ValueError("notify_observer requires a subject")
            _engine._require_entity(observed_id)
            note = str(payload.get("note") or f"automation notified: {observed_id} changed")
            observers = db.query(
                "SELECT source FROM relationships WHERE type='Observes' AND target=? ORDER BY id",
                (observed_id,),
            )
            notified: list[str] = []
            for rel in observers:
                observer_id = str(rel["source"])
                observed = _engine._get_entity(observed_id) or {}
                obs_id = db.new_id("obs")
                row = {
                    "id": obs_id,
                    "observer_id": observer_id,
                    "observed_id": observed_id,
                    "relationship_id": "",
                    "summary": note,
                    "data": {"observed_state": observed.get("state"), "observed_revision": db.revision() + 1,
                             "via": "automation"},
                    "at": db.now(),
                }
                db.execute(
                    "INSERT INTO observations(id, observer_id, observed_id, relationship_id, summary, data, at) "
                    "VALUES(?,?,?,?,?,?,?)",
                    (row["id"], row["observer_id"], row["observed_id"], row["relationship_id"],
                     row["summary"], db.dumps(row["data"]), row["at"]),
                )
                records["observations"].append(row)
                _engine._emit_event(records, "ObservationRecorded", "observation", obs_id, {"row": row})
                notified.append(observer_id)
            return {"kind": kind, "ok": True, "result": {"observed": observed_id, "notified": notified}}
        if kind == "reconstruct":
            result = _engine._op_reconstruct({}, records, cfg)
            return {"kind": kind, "ok": True, "result": {"report": result.get("report")}}
        if kind == "create_lineage":
            target = str(payload.get("subject_id") or subject or "").strip()
            if not target:
                raise ValueError("create_lineage requires a subject")
            phase = str(payload.get("phase") or "automation")
            note = str(payload.get("note") or "automation action")
            lineage_row = _engine._write_lineage(target, phase, note)
            records["lineage"].append(lineage_row)
            _engine._emit_event(records, "LineageRecorded", "entity", target, {"row": lineage_row})
            return {"kind": kind, "ok": True, "result": {"lineage_id": lineage_row["id"]}}
        if kind == "send_message":
            result = _engine._op_send_message(payload, records, cfg)
            return {"kind": kind, "ok": True, "result": result}
        raise ValueError(f"unknown action kind {kind!r}")
    except Exception as exc:  # recorded per action; the batch must survive
        return {"kind": kind, "ok": False, "error": f"{type(exc).__name__}: {exc}"}


def run_pass(
    records: dict[str, Any],
    cfg: dict[str, Any],
    *,
    force: bool = False,
    rule_ids: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Run one deterministic automation pass; returns per-rule firing reports.

    Args:
        records: the batch's change-records dict (events, states, ... grow here).
        cfg: effective configuration.
        force: evaluate ``state_is`` triggers against current state even when
            no matching event occurred (set by the ``evaluate_rules`` op).
        rule_ids: optional allow-list of rule ids to consider.
    """
    rows = db.query("SELECT * FROM rules WHERE enabled = 1 ORDER BY id")
    if rule_ids is not None:
        wanted = set(rule_ids)
        rows = [r for r in rows if str(r["id"]) in wanted]

    batch_events = list(records.get("events") or [])
    # Pre-pass universe state: the fixed condition set for this pass (D-5).
    state_snapshot: dict[str, dict[str, str]] = {
        "entities": {
            str(row["id"]): str(row["state"] or "")
            for row in db.query("SELECT id, state FROM entities")
        },
        "relationships": {
            str(row["id"]): str(row["state"] or "")
            for row in db.query("SELECT id, state FROM relationships")
        },
    }
    fired: list[dict[str, Any]] = []

    for raw in rows:
        rule = db.decode_row("rules", raw)
        trigger = rule.get("trigger") or {}
        matched, subject, reason = _trigger_matches(trigger, batch_events, force, state_snapshot)
        if not matched:
            continue

        action_reports = []
        for action in rule.get("actions") or []:
            action_reports.append(_run_action(action, records, cfg, subject))

        now = db.now()
        fire_count = int(rule.get("fire_count") or 0) + 1
        db.execute(
            "UPDATE rules SET fire_count = ?, last_fired_at = ? WHERE id = ?",
            (fire_count, now, rule["id"]),
        )
        rule["fire_count"] = fire_count
        rule["last_fired_at"] = now
        records["rules"].append(rule)

        report = {
            "rule_id": rule["id"],
            "name": rule.get("name"),
            "trigger": trigger,
            "matched": reason,
            "subject": subject,
            "forced": bool(force),
            "actions": action_reports,
        }
        fired.append(report)
        _engine._emit_event(
            records, "AutomationExecuted", "rule", rule["id"],
            {"rule": report},
        )
    return fired
