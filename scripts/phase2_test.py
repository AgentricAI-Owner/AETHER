"""Phase 2 governance + behavioral test suite (P2.1–P2.9, Enhancements A–D).

Run from the repository root:

    python scripts/phase2_test.py

Starts the server in a subprocess on port 8801 with ``AETHER_DATA_DIR``
pointed at a fresh temp directory, then validates every Phase 2 deliverable
against the live API:

    P2.1  behavioral relationship framework (lifecycle, behavior, evolution)
    P2.2  behavioral relationship types
    P2.3  agent primitive (memory, messaging preconditions)
    P2.4  event system (first-class, persisted, replayable)
    P2.5  observation framework (subscription-gated, durable history)
    P2.6  agent communication (searchable, persistent)
    P2.7  infrastructure bindings (manifestations; archived + restored)
    P2.8  semantic automation (deterministic, single-pass, auditable)
    P2.9  governance hardening gates (Core Five, atomicity, read-only
          history, reconstruction-before-replacement, persistence)
    Enh A lineage visualization data (event replay + lineage rows)
    Enh B time navigation (derived history; viewing never alters history)
    Enh C agent profiles
    Enh D health states (config + behavior influence)

Exits non-zero on any failure and always kills the subprocess.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
PORT = int(os.environ.get("AETHER_PHASE2_PORT", "8801"))
BASE = f"http://127.0.0.1:{PORT}"
PRIMITIVES = ["Identity", "Relationship", "State", "Evolution", "Persistence"]
PHASES = ["identity", "relationships", "knowledge", "manifestation", "validated"]
GENESIS_REL_TYPES = {
    "Connected_To", "Depends_On", "Communicates_With", "Hosts", "Contains",
    "Uses", "Owns", "Reports_To", "Creates", "Observes", "Extends",
}
BEHAVIORAL_REL_TYPES = {
    "Protects", "Maintains", "Triggers", "Learns_From", "Delegates_To",
    "Coordinates_With", "Governs", "Monitors", "Reconstructs",
}
HEALTH_STATES = {"Healthy", "Degraded", "Warning", "Failed", "Recovering", "Reconstructed"}
COMM_TOKEN = "phase2-comm-token-9137"

_results: list[tuple[str, bool, str]] = []


def check(name: str, condition: Any, detail: str = "") -> bool:
    """Record a named assertion as PASS or FAIL and print it."""
    ok = bool(condition)
    _results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not ok else ""))
    return ok


def request(method: str, path: str, body: Any = None, timeout: float = 20.0) -> tuple[int, Any]:
    """HTTP helper returning ``(status_code, parsed_json_or_text)``."""
    data = None
    headers = {"Accept": "application/json"}
    if body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - loopback
            raw = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8", "replace")
        status = exc.code
    try:
        return status, json.loads(raw)
    except json.JSONDecodeError:
        return status, {"raw": raw}


def ops(payload_ops: list[dict[str, Any]]) -> Any:
    """POST a batch through the /api/operations contract."""
    status, data = request("POST", "/api/operations", {"ops": payload_ops})
    if status != 200:
        raise AssertionError(f"POST /api/operations -> HTTP {status}: {data}")
    return data


def op_results(result: dict[str, Any]) -> list[dict[str, Any]]:
    """Per-op result entries (excludes the batch-level automation entry)."""
    return [r for r in result.get("results", []) if r.get("id") != "automation"]


def automation_entries(result: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in result.get("results", []) if r.get("id") == "automation"]


def find_entity(universe: dict[str, Any], entity_id: str) -> dict[str, Any] | None:
    for entity in universe.get("entities", []):
        if entity.get("id") == entity_id:
            return entity
    return None


def find_rel(universe: dict[str, Any], rel_id: str) -> dict[str, Any] | None:
    for rel in universe.get("relationships", []):
        if rel.get("id") == rel_id:
            return rel
    return None


def start_server(data_dir: Path, log_path: Path) -> subprocess.Popen[bytes]:
    """Launch ``python -m server`` against ``data_dir`` and return the process."""
    env = dict(os.environ)
    env["AETHER_DATA_DIR"] = str(data_dir)
    env["AETHER_PORT"] = str(PORT)
    env["AETHER_EMBED_PROVIDER"] = "local"  # deterministic/offline
    env["PYTHONIOENCODING"] = "utf-8"
    log = log_path.open("ab")
    return subprocess.Popen(
        [sys.executable, "-m", "server"],
        cwd=str(REPO_ROOT),
        env=env,
        stdout=log,
        stderr=subprocess.STDOUT,
    )


def wait_for_health(timeout: float = 45.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            status, data = request("GET", "/api/health", timeout=3.0)
            if status == 200 and data.get("ok"):
                return True
        except Exception:
            pass
        time.sleep(0.3)
    return False


def stop_server(proc: subprocess.Popen[bytes] | None) -> None:
    if proc is None:
        return
    try:
        proc.kill()
        proc.wait(timeout=15)
    except Exception:
        pass


def main() -> int:
    temp_root = Path(tempfile.mkdtemp(prefix="aether_phase2_"))
    data_dir = temp_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = temp_root / "server.log"
    proc: subprocess.Popen[bytes] | None = None

    try:
        # ---- boot ---------------------------------------------------------
        proc = start_server(data_dir, log_path)
        if not check("server starts and answers /api/health", wait_for_health()):
            if log_path.exists():
                print(log_path.read_text("utf-8", "replace")[-4000:])
            return 1

        # ---- P2.9/P2.2: configuration contract ----------------------------
        status, health = request("GET", "/api/health")
        check("health.primitives == Core Five", health.get("primitives") == PRIMITIVES, str(health.get("primitives")))
        universe = request("GET", "/api/universe")[1]
        cfg = universe.get("config", {})
        configured_rels = set(cfg.get("relationship_types", []))
        check("P2.2: Genesis 11 relationship types preserved",
              GENESIS_REL_TYPES <= configured_rels,
              f"missing: {sorted(GENESIS_REL_TYPES - configured_rels)}")
        check("P2.2: 9 behavioral relationship types present",
              BEHAVIORAL_REL_TYPES <= configured_rels,
              f"missing: {sorted(BEHAVIORAL_REL_TYPES - configured_rels)}")
        check("config: relationship_types == 20", len(configured_rels) == 20, str(len(configured_rels)))
        configured_states = set(cfg.get("states", []))
        check("Enh D: health states in config", set(cfg.get("health_states", [])) == HEALTH_STATES,
              str(cfg.get("health_states")))
        check("Enh D: health states are states",
              HEALTH_STATES <= configured_states, f"missing: {sorted(HEALTH_STATES - configured_states)}")
        check("Enh D: state colors cover health states",
              set(cfg.get("state_colors", {})) >= HEALTH_STATES)
        check("P2.7: binding kinds in config",
              set(cfg.get("binding_kinds", [])) == {"host", "service", "process", "endpoint"},
              str(cfg.get("binding_kinds")))
        check("stats reports Phase 2 tables",
              {"events", "messages", "bindings", "agent_memory", "observations", "rules"}
              <= set(request("GET", "/api/stats")[1].get("counts", {})),
              str(request("GET", "/api/stats")[1].get("counts")))

        # ---- P2.3: agent primitive ---------------------------------------
        result = ops([
            {"id": "p2-e1", "kind": "create_entity", "payload": {"id": "ent_core", "name": "Core", "type": "Node", "purpose": "phase 2 core"}},
            {"id": "p2-e2", "kind": "create_entity", "payload": {"id": "ent_edge", "name": "Edge", "type": "Node", "purpose": "phase 2 edge"}},
            {"id": "p2-e3", "kind": "create_entity", "payload": {"id": "agent_a", "name": "Agent A", "type": "Agent", "purpose": "observer agent"}},
            {"id": "p2-e4", "kind": "create_entity", "payload": {"id": "agent_b", "name": "Agent B", "type": "Agent", "purpose": "peer agent"}},
        ])
        check("P2.3: entities + agents created", result.get("ok") is True, str(result.get("error")))
        universe = request("GET", "/api/universe")[1]
        check("P2.3: agent entities persisted with type Agent",
              all((find_entity(universe, a) or {}).get("type") == "Agent" for a in ("agent_a", "agent_b")))

        result = ops([
            {"id": "p2-m1", "kind": "add_agent_memory",
             "payload": {"agent_id": "agent_a", "content": "watch the core", "kind": "directive"}},
        ])
        check("P2.3: add_agent_memory ok for Agent", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-m2", "kind": "add_agent_memory",
             "payload": {"agent_id": "ent_core", "content": "not an agent"}},
        ])
        check("P2.3: add_agent_memory rejected for non-Agent",
              result.get("ok") is False and "Agent" in str(result.get("error")),
              str(result.get("error")))

        result = ops([
            {"id": "p2-msg1", "kind": "send_message",
             "payload": {"from": "agent_a", "to": "agent_b", "subject": "handshake",
                         "body": f"hello {COMM_TOKEN}", "thread_id": "th-1"}},
        ])
        check("P2.6: agent-to-agent message ok", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-msg2", "kind": "send_message",
             "payload": {"from": "agent_a", "to": "ent_core", "body": "nope"}},
        ])
        check("P2.6: message to non-Agent rejected",
              result.get("ok") is False and "Agent" in str(result.get("error")),
              str(result.get("error")))
        status, messages = request("GET", "/api/messages?agent_id=agent_a")
        check("P2.6: GET /api/messages returns the message",
              status == 200 and messages.get("count", 0) >= 1
              and any(COMM_TOKEN in str(m.get("body")) for m in messages.get("messages", [])),
              str(messages)[:300])
        status, search = request("GET", f"/api/search?q={COMM_TOKEN}")
        check("P2.6: messages are searchable",
              status == 200 and any(r.get("kind") == "message" for r in search.get("results", [])),
              str(search)[:300])

        # ---- P2.2: behavioral relationship types --------------------------
        behavioral_ops = [
            {"id": f"p2-rel-{i}", "kind": "create_relationship",
             "payload": {"type": rel_type, "source": "ent_core", "target": "ent_edge"}}
            for i, rel_type in enumerate(sorted(BEHAVIORAL_REL_TYPES))
        ]
        result = ops(behavioral_ops)
        check("P2.2: all 9 behavioral relationship types creatable",
              result.get("ok") is True and all(r.get("ok") for r in op_results(result)),
              str(result.get("error")))

        result = ops([
            {"id": "p2-rel-obs", "kind": "create_relationship",
             "payload": {"type": "Observes", "source": "agent_a", "target": "ent_core"}},
            {"id": "p2-rel-obs2", "kind": "create_relationship",
             "payload": {"type": "Observes", "source": "agent_b", "target": "ent_edge"}},
            {"id": "p2-rel-beh", "kind": "create_relationship",
             "payload": {"id": "rel_beh", "type": "Connected_To", "source": "ent_core", "target": "ent_edge",
                         "metadata": {"behavior": {"propagate_state": True}, "lifecycle": "proposed"}}},
        ])
        check("P2.1: behavior-enabled relationship created with lifecycle proposed",
              result.get("ok") is True, str(result.get("error")))
        universe = request("GET", "/api/universe")[1]
        rel_beh = find_rel(universe, "rel_beh")
        check("P2.1: relationship metadata carries behavior + lifecycle",
              rel_beh is not None and rel_beh.get("metadata", {}).get("lifecycle") == "proposed"
              and rel_beh.get("metadata", {}).get("behavior", {}).get("propagate_state") is True,
              str(rel_beh))

        # ---- P2.1: lifecycle, evolution, lineage --------------------------
        result = ops([
            {"id": "p2-lc1", "kind": "update_relationship",
             "payload": {"id": "rel_beh", "patch": {"lifecycle": "active", "health": 0.9}}},
        ])
        check("P2.1: lifecycle proposed -> active", result.get("ok") is True, str(result.get("error")))
        universe = request("GET", "/api/universe")[1]
        rel_beh = find_rel(universe, "rel_beh")
        check("P2.1: lifecycle stored on relationship",
              rel_beh is not None and rel_beh.get("metadata", {}).get("lifecycle") == "active",
              str(rel_beh))
        check("P2.1: relationship evolution recorded (subject_type=relationship)",
              any(e.get("entity_id") == "rel_beh" and e.get("subject_type") == "relationship"
                  for e in universe.get("evolutions", [])),
              str([e for e in universe.get("evolutions", []) if e.get("entity_id") == "rel_beh"])[:300])
        check("P2.1: relationship lineage recorded",
              any(l.get("entity_id") == "rel_beh" for l in universe.get("lineage", [])))
        check("P2.1: relationship id unchanged across evolution",
              rel_beh is not None and rel_beh.get("id") == "rel_beh")

        # ---- P2.1/D-3: behavior propagation ------------------------------
        result = ops([
            {"id": "p2-st1", "kind": "set_state",
             "payload": {"subject_type": "entity", "subject_id": "ent_core", "state": "Degraded",
                         "reason": "behavior test"}},
        ])
        entry = op_results(result)[0] if op_results(result) else {}
        check("P2.1: state change reports propagation",
              result.get("ok") is True and any(p.get("entity_id") == "ent_edge"
                                               for p in entry.get("propagated", [])),
              str(entry))
        universe = request("GET", "/api/universe")[1]
        check("P2.1: target entity received propagated state",
              (find_entity(universe, "ent_edge") or {}).get("state") == "Degraded",
              str((find_entity(universe, "ent_edge") or {}).get("state")))
        check("P2.1: propagation recorded in state history naming the relationship",
              any(s.get("subject_id") == "ent_edge" and "rel_beh" in str(s.get("reason"))
                  for s in universe.get("states", [])),
              str([s for s in universe.get("states", []) if s.get("subject_id") == "ent_edge"])[:300])
        check("P2.4: propagation emits StateChanged event with via_relationship",
              any(e.get("kind") == "StateChanged" and e.get("subject_id") == "ent_edge"
                  and (e.get("data") or {}).get("via_relationship") == "rel_beh"
                  for e in universe.get("events", [])))

        # Non-Active relationship must not propagate.
        result = ops([
            {"id": "p2-lc2", "kind": "update_relationship",
             "payload": {"id": "rel_beh", "patch": {"state": "Inactive"}}},
            {"id": "p2-st2", "kind": "set_state",
             "payload": {"subject_type": "entity", "subject_id": "ent_core", "state": "Failed",
                         "reason": "isolated test"}},
        ])
        universe = request("GET", "/api/universe")[1]
        check("P2.1: suspended link does not propagate",
              result.get("ok") is True
              and (find_entity(universe, "ent_edge") or {}).get("state") == "Degraded"
              and (find_entity(universe, "ent_core") or {}).get("state") == "Failed",
              str((find_entity(universe, "ent_edge") or {}).get("state")))

        # ---- P2.5: observation framework ---------------------------------
        result = ops([
            {"id": "p2-obs1", "kind": "record_observation",
             "payload": {"observer_id": "agent_a", "observed_id": "ent_edge", "note": "no subscription"}},
        ])
        check("P2.5: observation without subscription rejected",
              result.get("ok") is False and "subscription" in str(result.get("error")),
              str(result.get("error")))
        result = ops([
            {"id": "p2-obs2", "kind": "record_observation",
             "payload": {"observer_id": "agent_a", "observed_id": "ent_core", "note": "core looks degraded"}},
        ])
        check("P2.5: observation with Observes subscription ok",
              result.get("ok") is True, str(result.get("error")))
        status, observations = request("GET", "/api/observations?observer_id=agent_a")
        check("P2.5: GET /api/observations returns the observation",
              status == 200 and observations.get("count", 0) >= 1, str(observations)[:300])

        # ---- P2.8: semantic automation -----------------------------------
        # rule_a / rule_b: deterministic id-ordered firing on EntityCreated.
        result = ops([
            {"id": "p2-ra", "kind": "create_rule",
             "payload": {"id": "rule_a", "name": "lineage on create A",
                         "trigger": {"kind": "on_event", "event": "EntityCreated"},
                         "actions": [{"kind": "create_lineage",
                                      "subject_id": "$subject", "phase": "automation", "note": "rule_a"}]}},
            {"id": "p2-rb", "kind": "create_rule",
             "payload": {"id": "rule_b", "name": "lineage on create B",
                         "trigger": {"kind": "on_event", "event": "EntityCreated"},
                         "actions": [{"kind": "create_lineage",
                                      "subject_id": "$subject", "phase": "automation", "note": "rule_b"}]}},
        ])
        check("P2.8: rules created", result.get("ok") is True, str(result.get("error")))

        result = ops([
            {"id": "p2-auto1", "kind": "create_entity",
             "payload": {"id": "ent_auto", "name": "Auto", "type": "Node", "purpose": "automation target"}},
        ])
        entries = automation_entries(result)
        fired_ids = [f.get("rule_id") for f in (entries[0].get("fired") if entries else [])]
        check("P2.8: batch-end automation fires matching rules once each",
              result.get("ok") is True and len(entries) == 1 and len(fired_ids) == 2,
              str(result.get("results"))[:400])
        check("P2.8: rules fire in deterministic id order", fired_ids == ["rule_a", "rule_b"], str(fired_ids))
        universe = request("GET", "/api/universe")[1]
        auto_lineage = [l for l in universe.get("lineage", [])
                        if l.get("entity_id") == "ent_auto" and l.get("phase") == "automation"]
        check("P2.8: rule action create_lineage executed",
              len(auto_lineage) >= 2, str(auto_lineage)[:300])
        check("P2.8: AutomationExecuted events recorded",
              sum(1 for e in universe.get("events", []) if e.get("kind") == "AutomationExecuted") >= 2,
              str(sum(1 for e in universe.get("events", []) if e.get("kind") == "AutomationExecuted")))
        rules_after_one = {r["id"]: r.get("fire_count") for r in universe.get("rules", [])}
        check("P2.8: fire_count persisted per rule",
              rules_after_one.get("rule_a") == 1 and rules_after_one.get("rule_b") == 1,
              str(rules_after_one))

        # Once per batch: 3 creates in one batch -> each rule fires once.
        result = ops([
            {"id": f"p2-multi-{i}", "kind": "create_entity",
             "payload": {"id": f"ent_multi_{i}", "name": f"Multi {i}", "type": "Node"}}
            for i in range(1, 4)
        ])
        entries = automation_entries(result)
        fired = entries[0].get("fired") if entries else []
        check("P2.8: rules fire once per batch (not once per event)",
              result.get("ok") is True and len(fired) == 2
              and all(f.get("rule_id") in ("rule_a", "rule_b") for f in fired),
              str(fired)[:300])
        universe = request("GET", "/api/universe")[1]
        rules_now = {r["id"]: r.get("fire_count") for r in universe.get("rules", [])}
        check("P2.8: fire_count incremented by exactly one per batch",
              rules_now.get("rule_a") == 2 and rules_now.get("rule_b") == 2, str(rules_now))

        # Atomicity: a failing batch must roll back rule changes + automation.
        result = ops([
            {"id": "p2-ratomic", "kind": "create_rule",
             "payload": {"id": "rule_atomic", "name": "must not persist",
                         "trigger": {"kind": "on_event", "event": "EntityCreated"},
                         "actions": [{"kind": "create_lineage", "subject_id": "$subject"}]}},
            {"id": "p2-bad", "kind": "create_entity", "payload": {"name": ""}},
        ])
        check("P2.9: failing batch rejected", result.get("ok") is False, str(result.get("error")))
        universe = request("GET", "/api/universe")[1]
        rule_ids = {r["id"] for r in universe.get("rules", [])}
        check("P2.9: failed batch rolled back rule creation",
              "rule_atomic" not in rule_ids, str(sorted(rule_ids)))
        rules_after_fail = {r["id"]: r.get("fire_count") for r in universe.get("rules", [])}
        check("P2.9: failed batch ran no automation",
              rules_after_fail.get("rule_a") == 2 and rules_after_fail.get("rule_b") == 2,
              str(rules_after_fail))

        # state_is condition rules: event-driven and forced evaluation.
        result = ops([
            {"id": "p2-rstate", "kind": "create_rule",
             "payload": {"id": "rule_state", "name": "lineage when Failed",
                         "trigger": {"kind": "state_is", "state": "Failed", "subject_type": "entity"},
                         "actions": [{"kind": "create_lineage",
                                      "subject_id": "$subject", "phase": "automation", "note": "saw failure"}]}},
            {"id": "p2-rheal", "kind": "create_rule",
             "payload": {"id": "rule_fail_heal", "name": "heal from Failed",
                         "trigger": {"kind": "state_is", "state": "Failed", "subject_type": "entity"},
                         "actions": [{"kind": "set_state", "subject_type": "entity",
                                      "subject_id": "$subject", "state": "Recovering",
                                      "reason": "automation heal"}]}},
        ])
        check("P2.8: state_is rules created", result.get("ok") is True, str(result.get("error")))

        result = ops([{"id": "p2-eval", "kind": "evaluate_rules", "payload": {}}])
        entries = automation_entries(result)
        fired = entries[0].get("fired") if entries else []
        fired_by_id = {f.get("rule_id"): f for f in fired}
        check("P2.8: evaluate_rules forces a deterministic pass",
              result.get("ok") is True and "rule_state" in fired_by_id
              and "rule_fail_heal" in fired_by_id,
              str(fired)[:400])
        check("P2.8: forced state_is binds current-state subject",
              fired_by_id.get("rule_state", {}).get("subject") == "ent_core"
              and fired_by_id.get("rule_state", {}).get("forced") is True,
              str(fired_by_id.get("rule_state")))
        universe = request("GET", "/api/universe")[1]
        check("P2.8: forced heal action applied (Failed -> Recovering)",
              (find_entity(universe, "ent_core") or {}).get("state") == "Recovering",
              str((find_entity(universe, "ent_core") or {}).get("state")))

        # Event-driven state_is + heal in the same pass, id order, no recursion.
        result = ops([
            {"id": "p2-st3", "kind": "set_state",
             "payload": {"subject_type": "entity", "subject_id": "ent_edge", "state": "Failed",
                         "reason": "heal test"}},
        ])
        entries = automation_entries(result)
        fired = entries[0].get("fired") if entries else []
        fired_ids = [f.get("rule_id") for f in fired]
        universe = request("GET", "/api/universe")[1]
        check("P2.8: state_is rules fire on transition event, id order, single pass",
              result.get("ok") is True and len(entries) == 1
              and fired_ids == ["rule_fail_heal", "rule_state"],
              str(fired_ids))
        check("P2.8: automation healed the entity within the same batch",
              (find_entity(universe, "ent_edge") or {}).get("state") == "Recovering",
              str((find_entity(universe, "ent_edge") or {}).get("state")))

        # notify_observer action: Observes relationship delivers the notice.
        result = ops([
            {"id": "p2-rnotify", "kind": "create_rule",
             "payload": {"id": "rule_notify", "name": "notify observers on state change",
                         "trigger": {"kind": "on_event", "event": "StateChanged", "subject_type": "entity"},
                         "actions": [{"kind": "notify_observer", "subject_id": "$subject",
                                      "note": "automation watch"}]}},
        ])
        check("P2.8: notify rule created", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-st4", "kind": "set_state",
             "payload": {"subject_type": "entity", "subject_id": "ent_core", "state": "Reconstructed",
                         "reason": "notify test"}},
        ])
        entries = automation_entries(result)
        fired = entries[0].get("fired") if entries else []
        notify_fire = next((f for f in fired if f.get("rule_id") == "rule_notify"), None)
        notify_action = (notify_fire or {}).get("actions", [{}])[0]
        check("P2.8: notify_observer delivered to Observes subscriber",
              notify_action.get("ok") is True
              and "agent_a" in (notify_action.get("result") or {}).get("notified", []),
              str(notify_fire)[:400])
        status, observations = request("GET", "/api/observations?observed_id=ent_core")
        check("P2.8: automation observation recorded",
              status == 200 and any(o.get("summary") == "automation watch"
                                    for o in observations.get("observations", [])),
              str(observations)[:300])

        # Disable every rule: later sections run with automation idle.
        disable_ops = [
            {"id": f"p2-off-{rid}", "kind": "update_rule",
             "payload": {"id": rid, "patch": {"enabled": False}}}
            for rid in ("rule_a", "rule_b", "rule_state", "rule_fail_heal", "rule_notify")
        ]
        result = ops(disable_ops)
        check("P2.8: rules disableable", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-final-create", "kind": "create_entity",
             "payload": {"id": "ent_final", "name": "Final", "type": "Node"}},
        ])
        check("P2.8: disabled rules do not fire",
              automation_entries(result) == [], str(result.get("results"))[:300])

        # ---- P2.7: infrastructure bindings -------------------------------
        result = ops([
            {"id": "p2-b1", "kind": "create_binding",
             "payload": {"entity_id": "ent_core", "kind": "host", "identifier": "srv-01",
                         "metadata": {"region": "local"}}},
            {"id": "p2-b2", "kind": "create_binding",
             "payload": {"id": "bind_victim", "entity_id": "ent_victim", "kind": "endpoint",
                         "identifier": "http://victim.local"}},
            {"id": "p2-e5", "kind": "create_entity",
             "payload": {"id": "ent_victim", "name": "Victim", "type": "Node", "purpose": "deletion test"}},
        ])
        # binding created before its entity exists must fail -> split batches
        check("P2.7: binding requires its identity first (atomic batch)",
              result.get("ok") is False, str(result.get("error")))
        result = ops([
            {"id": "p2-e5", "kind": "create_entity",
             "payload": {"id": "ent_victim", "name": "Victim", "type": "Node", "purpose": "deletion test"}},
        ])
        check("P2.7: victim entity created", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-b1", "kind": "create_binding",
             "payload": {"entity_id": "ent_core", "kind": "host", "identifier": "srv-01",
                         "metadata": {"region": "local"}}},
            {"id": "p2-b2", "kind": "create_binding",
             "payload": {"id": "bind_victim", "entity_id": "ent_victim", "kind": "endpoint",
                         "identifier": "http://victim.local"}},
        ])
        check("P2.7: bindings created", result.get("ok") is True, str(result.get("error")))
        result = ops([
            {"id": "p2-b3", "kind": "create_binding",
             "payload": {"entity_id": "ent_core", "kind": "banana", "identifier": "x"}},
        ])
        check("P2.7: invalid binding kind rejected",
              result.get("ok") is False and "allowed kinds" in str(result.get("error")),
              str(result.get("error")))
        status, bindings = request("GET", "/api/bindings?entity_id=ent_core")
        check("P2.7: GET /api/bindings lists the binding",
              status == 200 and bindings.get("count", 0) >= 1, str(bindings)[:300])

        # Binding loss never destroys identity.
        result = ops([
            {"id": "p2-b4", "kind": "delete_binding", "payload": {"id": "bind_victim"}},
        ])
        universe = request("GET", "/api/universe")[1]
        check("P2.7: binding loss leaves identity alive",
              result.get("ok") is True and find_entity(universe, "ent_victim") is not None,
              str(result.get("error")))
        # Re-attach a binding so the later deletion test archives one.
        result = ops([
            {"id": "p2-b5", "kind": "create_binding",
             "payload": {"id": "bind_victim", "entity_id": "ent_victim", "kind": "service",
                         "identifier": "svc://victim.core"}},
        ])
        check("P2.7: binding re-attached after loss", result.get("ok") is True, str(result.get("error")))

        # ---- Enh B: time navigation (read-only history) -------------------
        rev_before = request("GET", "/api/health")[1].get("revision")
        result = ops([
            {"id": "p2-late", "kind": "create_entity",
             "payload": {"id": "ent_late", "name": "Late", "type": "Node", "purpose": "history marker"}},
        ])
        check("Enh B: late entity created", result.get("ok") is True, str(result.get("error")))
        rev_after = request("GET", "/api/health")[1].get("revision")
        check("Enh B: revision advanced", int(rev_after) > int(rev_before),
              f"{rev_before} -> {rev_after}")

        status, hist_early = request("GET", f"/api/history?revision={rev_before}")
        check("Enh B: derive history at earlier revision",
              status == 200 and hist_early.get("derived") is True
              and find_entity(hist_early, "ent_late") is None
              and find_entity(hist_early, "ent_core") is not None,
              str(hist_early.get("error")) + f" entities={len(hist_early.get('entities', []))}")
        status, hist_now = request("GET", f"/api/history?revision={rev_after}")
        check("Enh B: later revision includes the late entity",
              status == 200 and find_entity(hist_now, "ent_late") is not None,
              str(len(hist_now.get("entities", []))))
        status, hist_zero = request("GET", "/api/history?revision=0")
        check("Enh B: revision 0 derives an empty universe",
              status == 200 and hist_zero.get("entities") == [] and hist_zero.get("relationships") == [],
              str(hist_zero)[:300])
        rev_mid_read = request("GET", "/api/health")[1].get("revision")
        check("Enh B: viewing history never alters history",
              int(rev_mid_read) == int(rev_after), f"{rev_mid_read} != {rev_after}")
        status, hist_index = request("GET", "/api/history")
        check("Enh B: history index lists revisions",
              status == 200 and hist_index.get("read_only") is True
              and len(hist_index.get("revisions", [])) >= 1
              and int(hist_index.get("current_revision", -1)) == int(rev_after),
              str(hist_index)[:300])
        status, bad_hist = request("GET", "/api/history?revision=999999")
        check("Enh B: out-of-range revision rejected read-only",
              status == 400, str(status))

        # ---- Enh A: lineage visualization data ----------------------------
        status, replay = request("GET", "/api/events/replay")
        seqs = [e.get("seq") for e in replay.get("events", [])]
        check("Enh A: event replay ordered oldest-first",
              status == 200 and seqs == sorted(seqs) and len(seqs) >= 10,
              str(seqs[:10]))
        check("Enh A: lineage rows exist for creation + automation phases",
              {"created", "automation"} <= {l.get("phase") for l in universe.get("lineage", [])},
              str({l.get("phase") for l in universe.get("lineage", [])}))

        # ---- Enh C: agent profiles ---------------------------------------
        status, agents = request("GET", "/api/agents")
        profile = next((a for a in agents.get("agents", []) if a.get("entity", {}).get("id") == "agent_a"), None)
        check("Enh C: GET /api/agents returns agent profiles",
              status == 200 and profile is not None, str(agents)[:300])
        check("Enh C: profile includes memory + traffic + relationships",
              profile is not None
              and profile.get("memory_count", 0) >= 1
              and profile.get("messages_sent", 0) >= 1
              and any(r.get("type") == "Observes" for r in profile.get("relationships", [])),
              str(profile)[:400] if profile else "no profile")

        # ---- Enh D: health states influence behavior ----------------------
        result = ops([
            {"id": "p2-h1", "kind": "set_state",
             "payload": {"subject_type": "entity", "subject_id": "agent_a", "state": "Recovering",
                         "reason": "health test"}},
        ])
        universe = request("GET", "/api/universe")[1]
        check("Enh D: health state accepted",
              result.get("ok") is True and (find_entity(universe, "agent_a") or {}).get("state") == "Recovering",
              str(result.get("error")))
        check("Enh D: agent recovery announces AgentActivated",
              any(e.get("kind") == "AgentActivated" and e.get("subject_id") == "agent_a"
                  and (e.get("data") or {}).get("health") == "Recovering"
                  for e in universe.get("events", [])))

        # ---- P2.4: event system ------------------------------------------
        status, events = request("GET", "/api/events?kind=EntityCreated&limit=500")
        check("P2.4: events endpoint filters by kind",
              status == 200 and events.get("count", 0) >= 6, str(events.get("count")))
        status, core_events = request("GET", "/api/events?subject_id=ent_core&limit=500")
        check("P2.4: events endpoint filters by subject",
              status == 200 and core_events.get("count", 0) >= 3
              and all(e.get("subject_id") == "ent_core" for e in core_events.get("events", [])),
              str(core_events.get("count")))
        current_rev = request("GET", "/api/health")[1].get("revision")
        status, all_events = request("GET", "/api/events?limit=1000")
        check("P2.4: every event carries a revision within range",
              status == 200 and all(0 <= int(e.get("revision", -1)) <= int(current_rev)
                                    for e in all_events.get("events", [])),
              str([e.get("revision") for e in all_events.get("events", [])[-5:]]))
        universe = request("GET", "/api/universe")[1]
        check("P2.4: events are first-class rows in the universe",
              len(universe.get("events", [])) >= 20, str(len(universe.get("events", []))))

        # ---- P2.9: export/import roundtrip -------------------------------
        status, exported = request("GET", "/api/export")
        bundle = exported.get("universe") or exported
        check("P2.9: export carries Phase 2 tables",
              status == 200 and len(bundle.get("messages", [])) >= 1
              and len(bundle.get("events", [])) >= 20
              and len(bundle.get("agent_memory", [])) >= 1
              and len(bundle.get("bindings", [])) >= 1
              and len(bundle.get("rules", [])) == 5,
              str({k: len(bundle.get(k, [])) for k in ("messages", "events", "agent_memory", "bindings", "rules")}))
        pre_counts = request("GET", "/api/stats")[1]["counts"]
        status, imported = request("POST", "/api/import", {"universe": bundle})
        post_counts = request("GET", "/api/stats")[1]["counts"]
        check("P2.9: import roundtrip preserves Phase 2 tables",
              status == 200 and imported.get("ok") is True
              and post_counts.get("messages") == pre_counts.get("messages")
              and post_counts.get("events") == pre_counts.get("events")
              and post_counts.get("rules") == pre_counts.get("rules")
              and post_counts.get("bindings") == pre_counts.get("bindings"),
              f"{status} {post_counts} vs {pre_counts}")
        status, bad_bundle = request("POST", "/api/import", {"universe": {
            "primitives": PRIMITIVES,
            "entities": [{"id": "ent_ok", "name": "Ok"}],
            "relationships": [],
            "bindings": [{"id": "bind_bad", "entity_id": "ent_ghost", "kind": "host", "identifier": "x"}],
        }})
        check("P2.9: import rejects bindings without identities",
              status == 400 and "ent_ghost" in str(bad_bundle),
              f"{status} {bad_bundle}")

        # ---- P2.9: reconstruction precedes replacement --------------------
        result = ops([
            {"id": "p2-del", "kind": "delete_entity", "payload": {"id": "ent_victim"}},
        ])
        universe = request("GET", "/api/universe")[1]
        check("P2.9: deletion removes identity row (tombstone path)",
              result.get("ok") is True and find_entity(universe, "ent_victim") is None,
              str(result.get("error")))
        status, bindings_after = request("GET", "/api/bindings?entity_id=ent_victim")
        check("P2.7: bindings archived with deleted identity",
              status == 200 and bindings_after.get("count") == 0, str(bindings_after))
        status, obs_after = request("GET", "/api/observations?observed_id=ent_victim")
        check("P2.5: observation history survives identity deletion",
              status == 200, str(obs_after)[:200])
        status, report = request("POST", "/api/reconstruct")
        universe = request("GET", "/api/universe")[1]
        restored = find_entity(universe, "ent_victim")
        check("P2.9: reconstruction restores the identity with the same id",
              status == 200 and restored is not None and restored.get("id") == "ent_victim"
              and report.get("identity_continuity") is True,
              json.dumps(report)[:600])
        check("P2.9: reconstruction phases in frozen order",
              [p.get("phase") for p in report.get("phases", [])] == PHASES,
              str([p.get("phase") for p in report.get("phases", [])]))
        status, bindings_restored = request("GET", "/api/bindings?entity_id=ent_victim")
        check("P2.7: bindings restored with their identity",
              status == 200 and bindings_restored.get("count", 0) >= 1, str(bindings_restored))
        validated = next((p for p in report.get("phases", []) if p.get("phase") == "validated"), {})
        check("P2.9: validated phase checks Phase 2 references",
              validated.get("ok") is True, str(validated))

        # ---- P2.9: persistence across restart ----------------------------
        pre_restart = request("GET", "/api/stats")[1]["counts"]
        stop_server(proc)
        proc = start_server(data_dir, log_path)
        check("server restarts on same data dir", wait_for_health())
        post_restart = request("GET", "/api/stats")[1]["counts"]
        check("P2.9: Phase 2 tables persist across restart",
              all(post_restart.get(k) == v for k, v in pre_restart.items()),
              f"{post_restart} vs {pre_restart}")
        status, replay2 = request("GET", "/api/events/replay")
        check("P2.9: event replay survives restart",
              status == 200 and replay2.get("count", 0) >= 20, str(replay2.get("count")))
        status, agents2 = request("GET", "/api/agents")
        check("Enh C: agent profiles survive restart",
              status == 200 and agents2.get("count", 0) >= 2, str(agents2.get("count")))
        status, rules2 = request("GET", "/api/rules")
        check("P2.8: rules survive restart",
              status == 200 and rules2.get("count") == 5
              and all(r.get("enabled") in (0, False) for r in rules2.get("rules", [])),
              str(rules2)[:300])
        status, hist2 = request("GET", "/api/history")
        check("Enh B: history index survives restart",
              status == 200 and len(hist2.get("revisions", [])) >= 1, str(hist2)[:300])

    except Exception as exc:
        check("phase2 test ran to completion", False, f"{type(exc).__name__}: {exc}")
        if log_path.exists():
            print("--- server log tail ---")
            print(log_path.read_text("utf-8", "replace")[-4000:])
    finally:
        stop_server(proc)

    passed = sum(1 for _, ok, _ in _results if ok)
    total = len(_results)
    failures = [(name, detail) for name, ok, detail in _results if not ok]
    print()
    print("=" * 60)
    print(f"PHASE 2 TEST: {passed}/{total} checks passed")
    for name, detail in failures:
        print(f"  FAIL: {name} -- {detail}")
    print("=" * 60)
    print("PASS" if passed == total and total > 0 else "FAIL")

    try:
        shutil.rmtree(temp_root, ignore_errors=True)
    except Exception:
        pass
    return 0 if (passed == total and total > 0) else 1


if __name__ == "__main__":
    sys.exit(main())
