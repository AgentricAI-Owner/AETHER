"""Phase 2.1 Universal Semantic Ingestion — governance test suite.

Run from the repository root:

    python scripts/ingest_test.py

Boots the server on a fresh data directory (port 8802) and proves the
directive's validation requirements:

    1. Format A and Format B describing identical information create
       identical semantic entities (JSON / YAML / TOML / XML).
    2. Identity assignment is deterministic (same input -> same ids).
    3. Relationships are deterministic (structural, declared, foreign keys).
    4. Reconstruction functions identically regardless of source format.
    5. Import-export cycle preserves meaning.
    6. Behavioral systems function identically regardless of format.
    7. Every required format imports without modification.
    8. The format never leaks into semantic data.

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
PORT = int(os.environ.get("AETHER_INGEST_PORT", "8802"))
BASE = f"http://127.0.0.1:{PORT}"

# The SAME information in four formats (string values keep mapping exact).
DATASET = {
    "team": {
        "name": "Platform Core",
        "purpose": "core infrastructure team",
        "member": [
            {"name": "alice", "role": "lead", "state": "Healthy"},
            {"name": "bob", "role": "operator"},
        ],
    }
}
JSON_SRC = json.dumps(DATASET, indent=2)
YAML_SRC = """
team:
  name: Platform Core
  purpose: core infrastructure team
  member:
    - name: alice
      role: lead
      state: Healthy
    - name: bob
      role: operator
""".strip()
TOML_SRC = """
[team]
name = "Platform Core"
purpose = "core infrastructure team"

[[team.member]]
name = "alice"
role = "lead"
state = "Healthy"

[[team.member]]
name = "bob"
role = "operator"
""".strip()
XML_SRC = """
<team>
  <name>Platform Core</name>
  <purpose>core infrastructure team</purpose>
  <member>
    <name>alice</name>
    <role>lead</role>
    <state>Healthy</state>
  </member>
  <member>
    <name>bob</name>
    <role>operator</role>
  </member>
</team>
""".strip()

SQL_SRC = """
CREATE TABLE authors (id INTEGER PRIMARY KEY, name TEXT);
CREATE TABLE posts (id INTEGER PRIMARY KEY, title TEXT, author_id INTEGER);
INSERT INTO authors (id, name) VALUES (1, 'ada');
INSERT INTO posts (id, title, author_id) VALUES (10, 'notes', 1);
""".strip()

NDJSON_SRC = '{"name": "alpha", "role": "scout"}\n{"name": "beta", "role": "guard"}\n'
CSV_SRC = "name,role,department\nalice,lead,platform\nbob,ops,platform\n"
MD_SRC = "# Platform\nCore infrastructure.\n\n## Services\n- api gateway\n- auth service"
TEXT_SRC = "First paragraph about the core.\n\nSecond paragraph about operations."

SAMPLES: dict[str, str] = {
    "json": JSON_SRC,
    "ndjson": NDJSON_SRC,
    "yaml": YAML_SRC,
    "toml": TOML_SRC,
    "xml": XML_SRC,
    "csv": CSV_SRC,
    "markdown": MD_SRC,
    "text": TEXT_SRC,
    "sql": SQL_SRC,
}
FILE_EXTENSIONS: dict[str, str] = {
    "json": "json", "ndjson": "ndjson", "yaml": "yaml", "toml": "toml",
    "xml": "xml", "csv": "csv", "markdown": "md", "text": "txt", "sql": "sql",
}

_results: list[tuple[str, bool, str]] = []


def check(name: str, condition: Any, detail: str = "") -> bool:
    ok = bool(condition)
    _results.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not ok else ""))
    return ok


def request(method: str, path: str, body: Any = None, raw: str | None = None,
            timeout: float = 30.0) -> tuple[int, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if raw is not None:
        data = raw.encode("utf-8")
        headers["Content-Type"] = "text/plain"
    elif body is not None:
        data = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(f"{BASE}{path}", data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - loopback
            raw_resp = resp.read().decode("utf-8")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw_resp = exc.read().decode("utf-8", "replace")
        status = exc.code
    try:
        return status, json.loads(raw_resp)
    except json.JSONDecodeError:
        return status, {"raw": raw_resp}


def preview(content: str, format_hint: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"content": content}
    if format_hint:
        payload["format"] = format_hint
    status, data = request("POST", "/api/ingest/preview", payload)
    if status != 200:
        raise AssertionError(f"preview -> HTTP {status}: {data}")
    return data


def ingest(content: str, format_hint: str | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {"content": content}
    if format_hint:
        payload["format"] = format_hint
    status, data = request("POST", "/api/ingest", payload)
    if status != 200:
        raise AssertionError(f"ingest -> HTTP {status}: {data}")
    return data


def ops(payload_ops: list[dict[str, Any]]) -> Any:
    status, data = request("POST", "/api/operations", {"ops": payload_ops})
    if status != 200:
        raise AssertionError(f"POST /api/operations -> HTTP {status}: {data}")
    return data


def universe() -> dict[str, Any]:
    return request("GET", "/api/universe")[1]


def find_entity(snap: dict[str, Any], entity_id: str) -> dict[str, Any] | None:
    for entity in snap.get("entities", []):
        if entity.get("id") == entity_id:
            return entity
    return None


def start_server(data_dir: Path, log_path: Path) -> subprocess.Popen[bytes]:
    env = dict(os.environ)
    env["AETHER_DATA_DIR"] = str(data_dir)
    env["AETHER_PORT"] = str(PORT)
    env["AETHER_EMBED_PROVIDER"] = "local"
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


def in_process_python_checks() -> None:
    """Python dict/object ingestion (server-internal path), against its own
    fresh data directory: parity with the JSON representation of the same
    information, plus non-dict object projection."""
    temp = Path(tempfile.mkdtemp(prefix="aether_ingest_py_"))
    os.environ["AETHER_DATA_DIR"] = str(temp)
    sys.path.insert(0, str(REPO_ROOT))
    import importlib

    from server import db as db_module
    from server import ingest as ingest_module

    importlib.reload(db_module)
    importlib.reload(ingest_module)
    db_module.connection()
    try:
        report = ingest_module.ingest_python(DATASET)
        check("P2.1: python dict ingestion creates entities",
              report.get("ok") and report["created"]["entities"] == 3, str(report)[:300])

        # Parity: the same information as JSON (fresh store) yields identical ids.
        for table in ("entities", "relationships", "states", "evolutions", "lineage",
                      "events", "observations", "messages", "rules", "bindings", "agent_memory"):
            db_module.execute(f"DELETE FROM {table}")
        report_json = ingest_module.ingest(JSON_SRC)
        ids_python = sorted(e["id"] for e in report["entities"])
        ids_json = sorted(e["id"] for e in report_json["entities"])
        check("P2.1: python dict and its JSON form produce identical entities",
              ids_python == ids_json and len(ids_json) == 3, f"{ids_python} vs {ids_json}")

        class Widget:  # python object (not a dict)
            def __init__(self) -> None:
                self.name = "gizmo"
                self.purpose = "projected via repr-safe path"

            def as_dict(self) -> dict[str, Any]:
                return {"name": self.name, "purpose": self.purpose}

        obj_report = ingest_module.ingest_python({"tool": Widget()})
        check("P2.1: python objects are projectable",
              obj_report.get("ok") and obj_report["created"]["entities"] >= 1, str(obj_report)[:300])
    finally:
        try:
            db_module.close()
        except Exception:
            pass
        shutil.rmtree(temp, ignore_errors=True)


def main() -> int:
    temp_root = Path(tempfile.mkdtemp(prefix="aether_ingest_"))
    data_dir = temp_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    log_path = temp_root / "server.log"
    proc: subprocess.Popen[bytes] | None = None

    try:
        proc = start_server(data_dir, log_path)
        if not check("server starts and answers /api/health", wait_for_health()):
            if log_path.exists():
                print(log_path.read_text("utf-8", "replace")[-4000:])
            return 1

        # ---- 1. format equivalence (identical information, identical entities)
        previews = {
            "json": preview(JSON_SRC),
            "yaml": preview(YAML_SRC),
            "toml": preview(TOML_SRC),
            "xml": preview(XML_SRC),
        }
        base = previews["json"]
        check("equivalence: json preview yields 3 entities / 2 relationships",
              base["canonical"] == {"entities": 3, "relationships": 2}, str(base["canonical"]))
        for label in ("yaml", "toml", "xml"):
            other = previews[label]
            check(f"equivalence: {label} == json (identical semantic entities)",
                  sorted(e["id"] for e in other["entities"]) == sorted(e["id"] for e in base["entities"])
                  and sorted((r["type"], r["source"], r["target"]) for r in other["relationships"])
                  == sorted((r["type"], r["source"], r["target"]) for r in base["relationships"]),
                  str(other["entities"])[:200])
            check(f"equivalence: {label} preserves state semantics (Healthy consumed)",
                  any(e["state"] == "Healthy" for e in other["entities"])
                  and all(e["state"] != "Healthy" or e["name"] == "alice" for e in other["entities"]),
                  str([(e["name"], e["state"]) for e in other["entities"]]))

        # ---- 2. identity assignment is deterministic
        again = preview(JSON_SRC)
        check("determinism: repeated normalization yields identical ids",
              [e["id"] for e in again["entities"]] == [e["id"] for e in base["entities"]],
              str([e["id"] for e in again["entities"]]))
        check("determinism: ids are content-derived (ing_ prefix, stable shape)",
              all(e["id"].startswith("ing_") and len(e["id"]) == 16 for e in base["entities"]),
              str([e["id"] for e in base["entities"]]))

        # ---- 3. relationships are deterministic (declared keys + SQL FK)
        ref_src = """
services:
  api:
    name: API
    depends_on: db
  db:
    name: Database
  web:
    name: Web
    part_of: API
""".strip()
        ref_preview = preview(ref_src)
        rel_types = sorted(r["type"] for r in ref_preview["relationships"])
        check("relationships: declared keys become typed relationships",
              ref_preview["relationships"] and "Depends_On" in rel_types and "Contains" in rel_types,
              str(ref_preview["relationships"]))
        check("relationships: key-segment resolution (depends_on: db -> 'Database' entity)",
              not ref_preview["unresolved_references"],
              str(ref_preview["unresolved_references"]))
        entities_by_name = {e["name"]: e["id"] for e in ref_preview["entities"]}
        api_id, web_id = entities_by_name.get("API"), entities_by_name.get("Web")
        check("relationships: part_of inverts (API contains Web)",
              api_id and web_id
              and any(r["type"] == "Contains" and r["source"] == api_id and r["target"] == web_id
                      for r in ref_preview["relationships"]),
              str([(r["type"], r["source"][-4:], r["target"][-4:]) for r in ref_preview["relationships"]]))
        sql_preview = preview(SQL_SRC)
        check("relationships: SQL foreign keys become Depends_On deterministically",
              any(r["type"] == "Depends_On" for r in sql_preview["relationships"]),
              str(sql_preview["relationships"]))
        sql_again = preview(SQL_SRC)
        check("relationships: SQL relationship ids identical across runs",
              sorted((r["type"], r["source"], r["target"]) for r in sql_preview["relationships"])
              == sorted((r["type"], r["source"], r["target"]) for r in sql_again["relationships"]))

        # ---- unresolved references reported, never phantom entities
        dangling = preview("a:\n  name: A\n  depends_on: ghost\n")
        check("governance: unresolved references reported",
              len(dangling["unresolved_references"]) == 1, str(dangling["unresolved_references"]))
        check("governance: unresolved references create no phantom entities",
              dangling["canonical"]["entities"] == 1, str(dangling["canonical"]))

        # ---- 4. acceptance: every required format imports without modification
        # (yaml/toml/xml describe the SAME information as the json sample, so
        # their identities already exist — created 0 with all entities skipped
        # as identical is the cross-format identity guarantee in action).
        samples_dir = temp_root / "samples"
        samples_dir.mkdir()
        for fmt, content in SAMPLES.items():
            path = samples_dir / f"sample.{FILE_EXTENSIONS[fmt]}"
            path.write_text(content, encoding="utf-8")
            raw = path.read_text(encoding="utf-8")
            status, report = request("POST", f"/api/ingest", raw)
            skipped_entities = len([s for s in report.get("skipped", []) if s.get("kind") == "entity"])
            check(f"acceptance: {fmt} file imports without modification",
                  status == 200 and report.get("ok") is True
                  and report.get("format") == fmt
                  and (report["created"]["entities"] >= 1
                       or skipped_entities >= report["canonical"]["entities"]),
                  f"{status} {json.dumps(report)[:220]}")
        skipped_equivalence = ingest(YAML_SRC)
        check("acceptance: yaml re-ingest after json is fully recognized as identical",
              skipped_equivalence["created"]["entities"] == 0
              and len([s for s in skipped_equivalence["skipped"] if s.get("kind") == "entity"])
              == skipped_equivalence["canonical"]["entities"],
              str(skipped_equivalence["skipped"])[:250])

        snap = universe()
        entity_count = len(snap.get("entities", []))
        check("acceptance: ingested universe populated",
              entity_count >= 20, str(entity_count))

        # ---- 5. no format leakage into semantic data
        leaked = [
            e for e in snap.get("entities", [])
            if any(k in (e.get("metadata") or {}) for k in ("format", "source_format"))
            or "yaml" in json.dumps(e.get("metadata") or {}).lower()
        ]
        check("governance: source format never leaks into entity data",
              not leaked, str(leaked)[:200])

        # ---- 6. idempotency + conflict governance
        before = len(universe().get("entities", []))
        report = ingest(JSON_SRC)
        after = len(universe().get("entities", []))
        check("idempotency: identical content re-ingests as a no-op",
              report["created"]["entities"] == 0 and after == before,
              str(report["created"]))
        # A true conflict: SAME identity (path + name + type), different content.
        conflicting = json.dumps({
            "team": {
                "name": "Platform Core",
                "purpose": "core infrastructure team",
                "member": [
                    {"name": "alice", "role": "lead-CHANGED", "state": "Healthy"},
                    {"name": "bob", "role": "operator"},
                ],
            }
        })
        report = ingest(conflicting)
        conflict_ids = [c["id"] for c in report.get("conflicts", [])]
        alice_id = next(e["id"] for e in preview(JSON_SRC)["entities"] if e["name"] == "alice")
        check("governance: conflicting content is reported, never replaced",
              conflict_ids == [alice_id] and report["created"]["entities"] == 0,
              str(report.get("conflicts"))[:300])
        snap = universe()
        alice_now = find_entity(snap, alice_id)
        check("governance: conflicting identity keeps original content",
              alice_now is not None
              and (alice_now.get("metadata") or {}).get("role") == "lead",
              str(alice_now)[:200])

        # ---- 7. preview/dry-run persists nothing
        pre_rev = request("GET", "/api/health")[1].get("revision")
        preview_count = len(universe().get("entities", []))
        dry = preview("extra:\n  name: Never Persisted\n")
        post_count = len(universe().get("entities", []))
        check("governance: preview (dry run) persists nothing",
              dry["dry_run"] is True and post_count == preview_count
              and request("GET", "/api/health")[1].get("revision") == pre_rev,
              f"{preview_count} -> {post_count}")

        # ---- 8. behavioral parity regardless of originating format
        ops([
            {"id": "ing-rule", "kind": "create_rule",
             "payload": {"id": "rule_ingest_watch", "name": "watch ingestion",
                         "trigger": {"kind": "on_event", "event": "EntityCreated"},
                         "actions": [{"kind": "create_lineage", "subject_id": "$subject",
                                      "phase": "automation", "note": "ingest watch"}]}},
        ])
        unique_json = json.dumps({"parity": {"name": "Parity JSON", "purpose": "parity"}})
        unique_yaml = "parity2:\n  name: Parity YAML\n  purpose: parity\n".strip()
        r1 = ingest(unique_json)
        r2 = ingest(unique_yaml)
        fired1 = r1.get("automation") or []
        fired2 = r2.get("automation") or []
        check("behavioral: automation fires for JSON ingestion",
              any(f.get("rule_id") == "rule_ingest_watch" for f in fired1), str(fired1)[:200])
        check("behavioral: automation fires for YAML ingestion",
              any(f.get("rule_id") == "rule_ingest_watch" for f in fired2), str(fired2)[:200])
        check("behavioral: identical behavior regardless of format",
              len(fired1) == len(fired2) == 1
              and [a.get("ok") for a in fired1[0].get("actions", [])]
              == [a.get("ok") for a in fired2[0].get("actions", [])]
              and all(a.get("ok") for a in fired1[0].get("actions", [])),
              f"{fired1} vs {fired2}")
        # disable to keep later counts clean
        ops([{"id": "ing-rule-off", "kind": "update_rule",
              "payload": {"id": "rule_ingest_watch", "patch": {"enabled": False}}}])

        # ---- 9. reconstruction parity for ingested identities
        parity_json = preview(unique_json)
        root_id = next(e["id"] for e in parity_json["entities"] if e["name"] == "Parity JSON")
        result = ops([{"id": "ing-del", "kind": "delete_entity", "payload": {"id": root_id}}])
        check("reconstruction: ingested identity deletable (tombstone)",
              result.get("ok") is True, str(result.get("error")))
        snap = universe()
        check("reconstruction: subtree removed with cascade",
              find_entity(snap, root_id) is None, str(root_id))
        status, report = request("POST", "/api/reconstruct")
        snap = universe()
        restored = find_entity(snap, root_id)
        check("reconstruction: ingested identity restored with the same id",
              status == 200 and report.get("identity_continuity") is True and restored is not None,
              json.dumps(report)[:400])
        check("reconstruction: ingested children restored with the same ids",
              all(find_entity(snap, e["id"]) is not None for e in parity_json["entities"]),
              str([e["id"] for e in parity_json["entities"]]))

        # ---- 10. export/import cycle preserves meaning
        exported = request("GET", "/api/export")[1]
        bundle = exported.get("universe") or exported
        canonical_entities = {e["id"]: e for e in preview(JSON_SRC)["entities"]}
        pre_counts = request("GET", "/api/stats")[1]["counts"]
        status, imported = request("POST", "/api/import", {"universe": bundle})
        post_counts = request("GET", "/api/stats")[1]["counts"]
        check("interchange: import-export cycle preserves meaning",
              status == 200 and imported.get("ok") is True
              and post_counts.get("entities") == pre_counts.get("entities")
              and post_counts.get("relationships") == pre_counts.get("relationships"),
              f"{status} {post_counts} vs {pre_counts}")
        snap = universe()
        check("interchange: ingested metadata survives the cycle",
              all(
                  all((find_entity(snap, entity_id) or {}).get("metadata", {}).get(k) == v
                      for k, v in entity["metadata"].items())
                  for entity_id, entity in canonical_entities.items()
              ),
              "metadata mismatch in roundtrip")

        # ---- 11. persistence across restart
        pre_counts = request("GET", "/api/stats")[1]["counts"]
        stop_server(proc)
        proc = start_server(data_dir, log_path)
        check("server restarts on same data dir", wait_for_health())
        post_counts = request("GET", "/api/stats")[1]["counts"]
        check("persistence: ingested universe survives restart",
              post_counts.get("entities") == pre_counts.get("entities")
              and post_counts.get("relationships") == pre_counts.get("relationships"),
              f"{post_counts} vs {pre_counts}")

        # ---- 12. API robustness
        status, bad = request("POST", "/api/ingest", {"content": "   "})
        check("robustness: empty content rejected", status == 400, f"{status} {bad}")
        status, bad = request("POST", "/api/ingest", {"content": "x", "format": "grpc"})
        check("robustness: unknown format rejected", status == 400, f"{status} {bad}")
        status, bad = request("POST", "/api/ingest", raw="<<<not xml>>>")
        # Malformed structured content degrades gracefully to plain text —
        # universal ingestion never rejects information it can read as text,
        # and never 500s on content it cannot parse.
        check("robustness: malformed content normalizes gracefully, never 500",
              status == 200 and bad.get("format") == "text" and bad.get("ok") is True,
              f"{status} {json.dumps(bad)[:200]}")

    except Exception as exc:
        check("ingest test ran to completion", False, f"{type(exc).__name__}: {exc}")
        if log_path.exists():
            print("--- server log tail ---")
            print(log_path.read_text("utf-8", "replace")[-4000:])
    finally:
        stop_server(proc)

    # ---- 13. python dicts/objects (in-process, isolated data dir)
    try:
        in_process_python_checks()
    except Exception as exc:
        check("python ingestion checks ran", False, f"{type(exc).__name__}: {exc}")

    passed = sum(1 for _, ok, _ in _results if ok)
    total = len(_results)
    failures = [(name, detail) for name, ok, detail in _results if not ok]
    print()
    print("=" * 60)
    print(f"INGEST TEST: {passed}/{total} checks passed")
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
