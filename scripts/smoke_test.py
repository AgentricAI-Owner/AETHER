"""End-to-end smoke test for the AETHER backend.

Run from the repository root:

    python scripts/smoke_test.py

Starts the server in a subprocess on port 8799 with ``AETHER_DATA_DIR``
pointed at a fresh temp directory, exercises the full semantic contract
(health, create, connect, state, evolution, move, search, embed, export,
reconstruct, import, delete + restore, persistence across restart) and prints
a PASS/FAIL summary. Exits non-zero on any failure and always kills the
subprocess.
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
PORT = int(os.environ.get("AETHER_SMOKE_PORT", "8799"))
BASE = f"http://127.0.0.1:{PORT}"
PRIMITIVES = ["Identity", "Relationship", "State", "Evolution", "Persistence"]
PHASES = ["identity", "relationships", "knowledge", "manifestation", "validated"]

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


def find_entity(universe: dict[str, Any], entity_id: str) -> dict[str, Any] | None:
    for entity in universe.get("entities", []):
        if entity.get("id") == entity_id:
            return entity
    return None


def start_server(data_dir: Path, log_path: Path) -> subprocess.Popen[bytes]:
    """Launch `python -m server` against ``data_dir`` and return the process."""
    env = dict(os.environ)
    env["AETHER_DATA_DIR"] = str(data_dir)
    env["AETHER_PORT"] = str(PORT)
    env["AETHER_EMBED_PROVIDER"] = "local"  # keep the test deterministic/offline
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
    temp_root = Path(tempfile.mkdtemp(prefix="aether_smoke_"))
    data_dir = temp_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = temp_root / "server.log"
    proc: subprocess.Popen[bytes] | None = None
    exported_universe: dict[str, Any] | None = None

    try:
        # ---- boot ---------------------------------------------------------
        proc = start_server(data_dir, log_path)
        if not check("server starts and answers /api/health", wait_for_health()):
            if log_path.exists():
                print(log_path.read_text("utf-8", "replace")[-4000:])
            return 1

        # ---- health -------------------------------------------------------
        status, health = request("GET", "/api/health")
        check("GET /api/health -> 200", status == 200, str(status))
        check("health.ok is true", health.get("ok") is True, str(health))
        check("health.version", health.get("version") == "0.1.0", str(health.get("version")))
        check("health.engine sqlite", health.get("engine") == "sqlite", str(health.get("engine")))
        check("health.storage_path points at aether.sqlite", str(health.get("storage_path", "")).endswith("aether.sqlite"))
        check("health.primitives == Core Five", health.get("primitives") == PRIMITIVES, str(health.get("primitives")))
        check(
            "health.counts shape",
            set(health.get("counts", {}).keys()) == {"entities", "relationships", "states", "evolutions"},
            str(health.get("counts")),
        )

        # ---- create 3 entities -------------------------------------------
        revision0 = int(health.get("revision", 0))
        result = ops(
            [
                {"id": "op-1", "kind": "create_entity", "payload": {"id": "ent_alpha", "name": "Alpha", "type": "Server", "purpose": "core node", "x": 0, "y": 0}},
                {"id": "op-2", "kind": "create_entity", "payload": {"id": "ent_beta", "name": "Beta", "type": "Database", "purpose": "storage"}},
                {"id": "op-3", "kind": "create_entity", "payload": {"id": "ent_gamma", "name": "Gamma", "type": "Agent", "purpose": "observer", "state": "Learning"}},
            ]
        )
        check("create 3 entities ok", result["ok"] is True, json.dumps(result)[:400])
        check("create 3 results all ok", [r["ok"] for r in result["results"]] == [True, True, True], str(result["results"]))
        check("create returns full entity records", len(result["records"]["entities"]) == 3)
        check("revision bumped on mutation", int(result["revision"]) == revision0 + 1, str(result["revision"]))
        check("initial states rows recorded", len(result["records"]["states"]) == 3)
        check("initial lineage 'created' rows recorded", len(result["records"]["lineage"]) == 3)

        universe = request("GET", "/api/universe")[1]
        check("universe holds 3 entities", len(universe.get("entities", [])) == 3, str(len(universe.get("entities", []))))
        check("universe.primitives == Core Five", universe.get("primitives") == PRIMITIVES)
        cfg = universe.get("config", {})
        check(
            "universe.config contract",
            set(cfg.keys()) >= {"relationship_types", "states", "state_colors", "relationship_colors", "default_entity_types"},
            str(list(cfg.keys())),
        )
        # D-8 (Phase 2): the config must remain a *superset* of the Genesis
        # eleven — Phase 2 extends the type system, never replaces it.
        genesis_types = {
            "Connected_To", "Depends_On", "Communicates_With", "Hosts", "Contains",
            "Uses", "Owns", "Reports_To", "Creates", "Observes", "Extends",
        }
        configured = set(cfg.get("relationship_types", []))
        check(
            "relationship_types is a superset of the Genesis 11",
            genesis_types <= configured,
            f"missing: {sorted(genesis_types - configured)}; configured={len(configured)}",
        )
        check("state_colors cover all states", set(cfg.get("state_colors", {})) >= set(cfg.get("states", [])))
        alpha = find_entity(universe, "ent_alpha")
        check("entity has identity fields", bool(alpha) and alpha.get("lineage", {}).get("generation") == 0, str(alpha))

        # ---- name de-duplication -----------------------------------------
        result = ops([{"id": "op-4", "kind": "create_entity", "payload": {"name": "Alpha"}}])
        check("duplicate name de-duplicated", result["ok"] and result["results"][0].get("renamed") is True, str(result["results"]))
        check("de-duplicated name is 'Alpha (2)'", result["results"][0].get("name") == "Alpha (2)", str(result["results"][0]))
        ops([{"id": "op-5", "kind": "delete_entity", "payload": {"id": result["results"][0]["entity_id"]}}])

        # ---- deterministic rollback on bad op ------------------------------
        result = ops(
            [
                {"id": "op-6", "kind": "create_entity", "payload": {"id": "ent_scratch", "name": "Scratch"}},
                {"id": "op-7", "kind": "create_relationship", "payload": {"type": "Not_A_Type", "source": "ent_alpha", "target": "ent_beta"}},
            ]
        )
        check("invalid relationship type rejected", result["ok"] is False, str(result["results"]))
        check(
            "error message lists allowed types",
            "Connected_To" in str(result["results"][-1].get("error", result.get("error"))),
            str(result),
        )
        universe = request("GET", "/api/universe")[1]
        check("failed batch rolled back entirely", find_entity(universe, "ent_scratch") is None)
        check("unknown op kind rejected",
              ops([{"id": "op-8", "kind": "explode", "payload": {}}])["ok"] is False)

        # ---- connect two entities -----------------------------------------
        result = ops(
            [{"id": "op-9", "kind": "create_relationship", "payload": {"type": "Connected_To", "source": "ent_alpha", "target": "ent_beta", "health": 0.9}}]
        )
        check("connect Alpha -> Beta", result["ok"] is True, str(result["results"]))
        relationship_id = result["results"][0].get("relationship_id")
        universe = request("GET", "/api/universe")[1]
        check("relationship persisted", any(r.get("id") == relationship_id for r in universe.get("relationships", [])))
        check("relationship endpoints resolve",
              all(find_entity(universe, r["source"]) and find_entity(universe, r["target"]) for r in universe.get("relationships", [])))
        duplicate = ops([{"id": "op-10", "kind": "create_relationship", "payload": {"type": "Connected_To", "source": "ent_alpha", "target": "ent_beta"}}])
        check("duplicate relationship rejected", duplicate["ok"] is False and "duplicate" in str(duplicate.get("error", "")).lower(), str(duplicate))

        # ---- set state ------------------------------------------------------
        result = ops([{"id": "op-11", "kind": "set_state", "payload": {"subject_type": "entity", "subject_id": "ent_beta", "state": "Healthy", "reason": "integrity check"}}])
        check("set_state ok", result["ok"] is True, str(result["results"]))
        check("set_state reports previous state", result["results"][0].get("previous_state") == "Active", str(result["results"][0]))
        universe = request("GET", "/api/universe")[1]
        beta = find_entity(universe, "ent_beta")
        check("entity state updated", beta is not None and beta.get("state") == "Healthy", str(beta and beta.get("state")))
        check(
            "state history row written",
            any(s.get("subject_id") == "ent_beta" and s.get("from_state") == "Active" and s.get("to_state") == "Healthy" for s in universe.get("states", [])),
        )

        # ---- evolve ---------------------------------------------------------
        result = ops([{"id": "op-12", "kind": "evolve_entity", "payload": {"id": "ent_alpha", "patch": {"purpose": "primary core node", "roles": ["orchestrator"], "capabilities": ["route"]}, "note": "grew up"}}])
        check("evolve_entity ok", result["ok"] is True, str(result["results"]))
        check("evolve increments generation", result["results"][0].get("generation") == 1, str(result["results"][0]))
        check("evolve preserves identity", result["results"][0].get("identity_changed") is True)
        universe = request("GET", "/api/universe")[1]
        alpha = find_entity(universe, "ent_alpha")
        check("evolution persisted with same id", alpha is not None and alpha["id"] == "ent_alpha" and alpha["lineage"]["generation"] == 1, str(alpha))
        check("purpose_history updated", "primary core node" in alpha.get("lineage", {}).get("purpose_history", []), str(alpha.get("lineage")))
        check("evolutions row recorded", any(e.get("entity_id") == "ent_alpha" for e in universe.get("evolutions", [])))
        check("identity lineage row recorded", any(l.get("phase") == "identity" and l.get("entity_id") == "ent_alpha" for l in universe.get("lineage", [])))

        # ---- move ------------------------------------------------------------
        result = ops([{"id": "op-13", "kind": "move_entity", "payload": {"id": "ent_alpha", "x": 42.5, "y": -17.25}}])
        universe = request("GET", "/api/universe")[1]
        alpha = find_entity(universe, "ent_alpha")
        check("move_entity updates representation", result["ok"] and alpha["representation"]["x"] == 42.5 and alpha["representation"]["y"] == -17.25, str(alpha and alpha.get("representation")))
        check("move_entity keeps identity", alpha["name"] == "Alpha" and alpha["lineage"]["generation"] == 1)

        # ---- search ------------------------------------------------------------
        status, search = request("GET", "/api/search?q=alpha&limit=10")
        check("GET /api/search -> 200", status == 200, str(status))
        top = search.get("results", [])
        check("search finds Alpha", any(r.get("kind") == "entity" and r.get("id") == "ent_alpha" for r in top), json.dumps(top))
        check("search scores are 0..1", all(0.0 <= float(r.get("score", 0)) <= 1.0 for r in top), json.dumps(top))
        check("search includes snippet", all("snippet" in r for r in top))
        status, empty = request("GET", "/api/search?q=")
        check("empty query returns empty results", status == 200 and empty.get("results") == [], str(empty))

        # ---- embed ---------------------------------------------------------------
        status, embedded = request("POST", "/api/embed", {"texts": ["semantic universe alpha", "beta database"]})
        check("POST /api/embed -> 200", status == 200, str(status))
        check("embed returns 2 vectors", len(embedded.get("embeddings", [])) == 2, str(embedded)[:300])
        check("embed dim is positive", int(embedded.get("dim", 0)) > 0, str(embedded))
        check("embed provider reported", isinstance(embedded.get("provider"), str) and bool(embedded.get("provider")))
        check("embeddings are deterministic",
              embedded.get("embeddings") == request("POST", "/api/embed", {"texts": ["semantic universe alpha", "beta database"]})[1].get("embeddings"))

        # ---- export ---------------------------------------------------------------
        status, bundle = request("GET", "/api/export")
        check("GET /api/export -> 200", status == 200, str(status))
        exported_universe = bundle.get("universe")
        check("export contains 5 primitives", isinstance(exported_universe, dict) and exported_universe.get("primitives") == PRIMITIVES)
        check("export has entities + relationships", exported_universe is not None and len(exported_universe.get("entities", [])) >= 3 and len(exported_universe.get("relationships", [])) >= 1)
        check("export metadata fields", bool(bundle.get("exported_at")) and bundle.get("version") == "0.1.0", str(bundle)[:200])

        # ---- reconstruct ------------------------------------------------------------
        status, report = request("POST", "/api/reconstruct")
        check("POST /api/reconstruct -> 200", status == 200, str(status))
        check("reconstruct phases in contract order", [p.get("phase") for p in report.get("phases", [])] == PHASES, str([p.get("phase") for p in report.get("phases", [])]))
        check("reconstruct identity continuity", report.get("identity_continuity") is True, json.dumps(report)[:600])
        check("reconstruct summary present", bool(report.get("summary")), str(report.get("summary")))

        # ---- gpu + stats -------------------------------------------------------------
        status, gpu = request("GET", "/api/gpu")
        check("GET /api/gpu -> 200", status == 200, str(status))
        check("gpu.detect contract", {"cuda_available", "devices", "torch", "backends", "provider", "notes"} <= set(gpu), str(list(gpu.keys())))
        check("gpu includes ollama probe", isinstance(gpu.get("ollama"), dict) and "available" in gpu["ollama"], str(gpu.get("ollama")))
        status, stats = request("GET", "/api/stats")
        check("GET /api/stats -> 200", status == 200, str(status))
        check("stats reports sqlite bytes", int(stats.get("sqlite_bytes", 0)) > 0, str(stats))
        check("stats reports uptime", float(stats.get("uptime_seconds", -1)) >= 0, str(stats))

        # ---- import ------------------------------------------------------------------
        status, imported = request("POST", "/api/import", {"universe": exported_universe})
        check("POST /api/import -> 200", status == 200, str(status))
        check("import ok + revision", imported.get("ok") is True and int(imported.get("revision", 0)) > 0, str(imported))
        bad_status, bad_import = request("POST", "/api/import", {"universe": {"primitives": ["Identity"]}})
        check("import rejects incomplete primitives", bad_status == 400 and "primitives" in str(bad_import), f"{bad_status} {bad_import}")
        universe = request("GET", "/api/universe")[1]
        check("GET /api/universe after import", len(universe.get("entities", [])) >= 3, str(len(universe.get("entities", []))))
        check("import recorded in lineage", any("universe imported" in str(l.get("note", "")) for l in universe.get("lineage", [])))

        # ---- delete + reconstruct restore -----------------------------------------------
        result = ops([{"id": "op-14", "kind": "delete_entity", "payload": {"id": "ent_gamma"}}])
        check("delete entity ok", result["ok"] is True, str(result["results"]))
        universe = request("GET", "/api/universe")[1]
        check("entity removed from universe", find_entity(universe, "ent_gamma") is None)
        check("deletion tombstoned for reconstruction",
              request("GET", "/api/stats")[1]["counts"]["entities"] == len(universe.get("entities", [])))
        status, report = request("POST", "/api/reconstruct")
        universe = request("GET", "/api/universe")[1]
        restored = find_entity(universe, "ent_gamma")
        check("reconstruct restores deleted entity", restored is not None, json.dumps(report)[:600])
        check("restored entity keeps identity",
              restored is not None and restored.get("name") == "Gamma" and restored.get("purpose") == "observer" and restored.get("id") == "ent_gamma",
              str(restored))
        check("identity continuity after restore", report.get("identity_continuity") is True, json.dumps(report)[:600])
        check("manifestation phase recovered the entity",
              any(p.get("phase") == "manifestation" and p.get("recovered", 0) >= 1 for p in report.get("phases", [])),
              json.dumps(report.get("phases")))

        # ---- bare list body ------------------------------------------------------------
        status, bare = request("POST", "/api/operations", [{"id": "op-15", "kind": "move_entity", "payload": {"id": "ent_delta_missing", "x": 1, "y": 1}}])
        check("bare list body accepted", status == 200 and bare.get("ok") is False and "not found" in str(bare.get("error", "")), str(bare))

        # ---- persistence across restart --------------------------------------------------
        pre_restart = request("GET", "/api/health")[1]
        stop_server(proc)
        proc = start_server(data_dir, log_path)
        check("server restarts on same data dir", wait_for_health())
        post_health = request("GET", "/api/health")[1]
        universe = request("GET", "/api/universe")[1]
        alpha = find_entity(universe, "ent_alpha")
        check("revision survives restart", int(post_health.get("revision", 0)) >= int(pre_restart.get("revision", 0)), f"{post_health.get('revision')} < {pre_restart.get('revision')}")
        check("identity persists across restart",
              alpha is not None and alpha.get("name") == "Alpha" and alpha.get("purpose") == "primary core node" and alpha.get("lineage", {}).get("generation") == 1,
              str(alpha))
        check("relationships persist across restart", len(universe.get("relationships", [])) >= 1, str(len(universe.get("relationships", []))))
        check("reconstruct idempotent after restart", request("POST", "/api/reconstruct")[1].get("identity_continuity") is True)

        # ---- SPA fallback ----------------------------------------------------------------
        status, spa = request("GET", "/index.html")
        check("non-api GET responds", status == 200, str(status))
        status, unknown = request("GET", "/api/definitely-not-real")
        check("unknown api route 404s", status == 404, f"{status} {unknown}")

    except Exception as exc:
        check("smoke test ran to completion", False, f"{type(exc).__name__}: {exc}")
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
    print(f"SMOKE TEST: {passed}/{total} checks passed")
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
