"""AETHER backend — FastAPI application.

Serves the semantic-engine JSON API under ``/api/*`` and the built frontend
from ``app/dist`` at ``/`` (with SPA fallback). Fully offline: no cloud, no
SaaS, no external database server.

Run with ``python -m server`` or ``python -m uvicorn server.main:app``.
"""
from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from starlette.concurrency import run_in_threadpool

from server import config as aconfig, db, embeddings, engine, gpu, ingest

VERSION = "0.1.0"
REPO_ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = REPO_ROOT / "app" / "dist"
STARTED_AT = time.monotonic()


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Open the store (creates schema + data directory) before serving."""
    db.connection()
    yield
    db.close()


app = FastAPI(title="AETHER Semantic Universe Engine", version=VERSION, lifespan=lifespan)

_EXPLICIT_PORTS = (5173, 4173, 8765, 8000, int(os.environ.get("AETHER_PORT", "8765")))
_allowed_origins: list[str] = []
for _host in ("http://localhost", "http://127.0.0.1"):
    for _port in dict.fromkeys(_EXPLICIT_PORTS):
        _allowed_origins.append(f"{_host}:{_port}")
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    # Any loopback dev port is accepted (Vite may pick a free port).
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


# --------------------------------------------------------------------------- #
# health / universe
# --------------------------------------------------------------------------- #
@app.get("/api/health")
def health() -> dict[str, Any]:
    """Liveness + engine identity: revision, storage path, counts, primitives."""
    cfg = aconfig.get_config()
    counts = db.counts()
    return {
        "ok": True,
        "version": VERSION,
        "engine": "sqlite",
        "storage_path": str(db.db_path()),
        "revision": db.revision(),
        "counts": {
            "entities": counts["entities"],
            "relationships": counts["relationships"],
            "states": counts["states"],
            "evolutions": counts["evolutions"],
        },
        "primitives": list(cfg["primitives"]),
    }


@app.get("/api/universe")
def universe() -> dict[str, Any]:
    """The full semantic universe: revision, config, and every primitive table."""
    return engine.snapshot()


# --------------------------------------------------------------------------- #
# operations / reconstruction
# --------------------------------------------------------------------------- #
@app.post("/api/operations")
async def operations(request: Request) -> Any:
    """Apply a batch of semantic operations (``{"ops":[...]}`` or a bare list)."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "request body must be valid JSON"}, status_code=400)
    if isinstance(body, list):
        ops = body
    elif isinstance(body, dict):
        ops = body.get("ops")
    else:
        ops = None
    if not isinstance(ops, list):
        return JSONResponse(
            {"ok": False, "error": "expected {\"ops\": [...]} or a bare list of operations"},
            status_code=400,
        )
    # Engine work runs in the threadpool: a large batch must not freeze the
    # event loop, or health/universe/static requests queue behind it.
    return await run_in_threadpool(engine.apply_operations, ops)


@app.post("/api/reconstruct")
def reconstruct() -> dict[str, Any]:
    """Run the Identity Reconstruction Protocol and return its phase report."""
    return engine.reconstruct_universe()


# --------------------------------------------------------------------------- #
# export / import
# --------------------------------------------------------------------------- #
@app.get("/api/export")
def export_endpoint() -> dict[str, Any]:
    """Portable export bundle for the whole universe."""
    return {"universe": engine.export_universe(), "exported_at": db.now(), "version": VERSION}


@app.post("/api/import")
async def import_endpoint(request: Request) -> Any:
    """Replace the stored universe with a validated import bundle."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "request body must be valid JSON"}, status_code=400)
    if not isinstance(body, dict):
        return JSONResponse({"ok": False, "error": "expected {\"universe\": {...}}"}, status_code=400)
    universe_payload = body.get("universe", body if "primitives" in body else None)
    if not isinstance(universe_payload, dict):
        return JSONResponse({"ok": False, "error": "missing 'universe' object"}, status_code=400)
    try:
        return await run_in_threadpool(engine.import_universe, universe_payload)
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


# --------------------------------------------------------------------------- #
# Phase 2.1 — Universal Semantic Ingestion
# --------------------------------------------------------------------------- #
async def _ingest_request(request: Request, *, force_dry_run: bool = False) -> Any:
    """Shared ingestion handler: JSON envelope or raw body; format from body
    or query. Every path takes the same pipeline — no format bypasses
    normalization."""
    content_type = (request.headers.get("content-type") or "").split(";")[0].strip().lower()
    format_hint = request.query_params.get("format")
    dry_run_param = request.query_params.get("dry_run")
    root_name = request.query_params.get("root_name")
    content: str | None = None
    explicit_dry_run: bool | None = None
    if content_type == "application/json":
        try:
            body = await request.json()
        except Exception:
            return JSONResponse({"ok": False, "error": "request body must be valid JSON"}, status_code=400)
        if isinstance(body, dict) and isinstance(body.get("content"), str):
            content = body["content"]
            format_hint = body.get("format") or format_hint
            root_name = body.get("root_name") or root_name
            if isinstance(body.get("dry_run"), bool):
                explicit_dry_run = body["dry_run"]
        elif isinstance(body, str):
            content = body
        else:
            return JSONResponse(
                {"ok": False, "error": 'expected {"content": str, "format"?: str, "dry_run"?: bool}'},
                status_code=400,
            )
    else:
        raw = await request.body()
        content = raw.decode("utf-8", "replace")
    if explicit_dry_run is not None:
        dry_run = explicit_dry_run
    elif force_dry_run:
        dry_run = True
    else:
        dry_run = str(dry_run_param or "").lower() in ("1", "true", "yes")
    try:
        return await run_in_threadpool(
            ingest.ingest, content, format_hint, dry_run=dry_run, root_name=root_name
        )
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
    except Exception as exc:  # parser errors surface as 400, never 500
        return JSONResponse({"ok": False, "error": f"ingest failed: {exc}"}, status_code=400)


@app.post("/api/ingest")
async def ingest_endpoint(request: Request) -> Any:
    """Universal Semantic Ingestion (Phase 2.1): any supported format →
    Canonical AETHER Record → deterministic identity assignment →
    relationship discovery → persistence → behavioral processing.
    The format is not the identity."""
    return await _ingest_request(request)


@app.post("/api/ingest/preview")
async def ingest_preview_endpoint(request: Request) -> Any:
    """Dry-run ingestion: returns the canonical record without persisting."""
    return await _ingest_request(request, force_dry_run=True)


# --------------------------------------------------------------------------- #
# search / embeddings / gpu / stats
# --------------------------------------------------------------------------- #
@app.get("/api/search")
def search(q: str = "", limit: int = 20) -> dict[str, Any]:
    """Score entities and relationships against a free-text query (0..1)."""
    return engine.search(q, limit)


@app.post("/api/embed")
async def embed_endpoint(request: Request) -> Any:
    """Embed texts with the active local provider (Ollama, else deterministic hash)."""
    try:
        body = await request.json()
    except Exception:
        return JSONResponse({"ok": False, "error": "request body must be valid JSON"}, status_code=400)
    texts = body.get("texts") if isinstance(body, dict) else None
    if not isinstance(texts, list) or not all(isinstance(t, str) for t in texts):
        return JSONResponse({"ok": False, "error": "expected {\"texts\": [str, ...]}"}, status_code=400)
    try:
        return await run_in_threadpool(embeddings.embed, texts)
    except Exception as exc:  # pragma: no cover - defensive
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


@app.get("/api/gpu")
def gpu_endpoint() -> dict[str, Any]:
    """Compute-layer capability probe plus local Ollama availability."""
    report = gpu.detect()
    ollama = embeddings.probe_ollama()
    report["ollama"] = {
        "available": bool(ollama.get("available")),
        "url": str(ollama.get("url")),
        "models": list(ollama.get("models") or []),
    }
    return report


@app.get("/api/stats")
def stats() -> dict[str, Any]:
    """Storage + runtime statistics."""
    counts = db.counts()
    path = db.db_path()
    try:
        size = path.stat().st_size if path.is_file() else 0
    except OSError:
        size = 0
    return {
        "counts": {
            "entities": counts["entities"],
            "relationships": counts["relationships"],
            "states": counts["states"],
            "evolutions": counts["evolutions"],
            "lineage": counts["lineage"],
            # Phase 2 (P2.4–P2.8)
            "events": counts["events"],
            "observations": counts["observations"],
            "messages": counts["messages"],
            "rules": counts["rules"],
            "bindings": counts["bindings"],
            "agent_memory": counts["agent_memory"],
        },
        "sqlite_bytes": int(size),
        "storage_path": str(path),
        "revision": db.revision(),
        "uptime_seconds": round(time.monotonic() - STARTED_AT, 3),
        "version": VERSION,
    }


# --------------------------------------------------------------------------- #
# Phase 2 (P2.4–P2.6, P2.8, Enhancement B) — read-only behavioral endpoints
# --------------------------------------------------------------------------- #
def _filter_rows(table: str, allowed: tuple[str, ...], params: dict[str, Any]) -> list[dict[str, Any]]:
    """Read rows from ``table`` applying equality filters for present params."""
    clauses: list[str] = []
    values: list[Any] = []
    for column in allowed:
        if params.get(column) not in (None, ""):
            clauses.append(f"{column} = ?")
            values.append(params[column])
    sql = f"SELECT * FROM {table}"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY rowid"
    return [db.decode_row(table, row) for row in db.query(sql, tuple(values))]


@app.get("/api/events")
def list_events(
    kind: str | None = None,
    subject_id: str | None = None,
    subject_type: str | None = None,
    revision: int | None = None,
    limit: int = 200,
) -> dict[str, Any]:
    """Persisted event log (first-class records, newest last). Read-only."""
    clauses: list[str] = []
    values: list[Any] = []
    if kind:
        clauses.append("kind = ?")
        values.append(kind)
    if subject_id:
        clauses.append("subject_id = ?")
        values.append(subject_id)
    if subject_type:
        clauses.append("subject_type = ?")
        values.append(subject_type)
    if revision is not None:
        clauses.append("revision = ?")
        values.append(int(revision))
    sql = "SELECT * FROM events"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY seq DESC LIMIT ?"
    values.append(max(1, min(int(limit), 1000)))
    rows = [db.decode_row("events", row) for row in db.query(sql, tuple(values))]
    return {"ok": True, "events": list(reversed(rows)), "count": len(rows), "read_only": True}


@app.get("/api/events/replay")
def replay_events(limit: int = 2000) -> dict[str, Any]:
    """Full ordered event replay (oldest first) for timeline visualization."""
    rows = db.query("SELECT * FROM events ORDER BY seq LIMIT ?", (max(1, min(int(limit), 5000)),))
    events = [db.decode_row("events", row) for row in rows]
    return {
        "ok": True,
        "events": events,
        "count": len(events),
        "current_revision": db.revision(),
        "read_only": True,
    }


@app.get("/api/observations")
def list_observations(observer_id: str | None = None, observed_id: str | None = None) -> dict[str, Any]:
    """Recorded observations (P2.5). History: survives identity deletion."""
    rows = _filter_rows("observations", ("observer_id", "observed_id", "relationship_id"),
                        {"observer_id": observer_id, "observed_id": observed_id})
    return {"ok": True, "observations": rows, "count": len(rows), "read_only": True}


@app.get("/api/messages")
def list_messages(agent_id: str | None = None, thread_id: str | None = None, limit: int = 200) -> dict[str, Any]:
    """Agent-to-agent communication (P2.6). History: persists across deletion."""
    clauses: list[str] = []
    values: list[Any] = []
    if agent_id:
        clauses.append("(from_agent = ? OR to_agent = ?)")
        values.extend([agent_id, agent_id])
    if thread_id:
        clauses.append("thread_id = ?")
        values.append(thread_id)
    sql = "SELECT * FROM messages"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY rowid DESC LIMIT ?"
    values.append(max(1, min(int(limit), 1000)))
    rows = [db.decode_row("messages", row) for row in db.query(sql, tuple(values))]
    return {"ok": True, "messages": list(reversed(rows)), "count": len(rows), "read_only": True}


@app.get("/api/bindings")
def list_bindings(entity_id: str | None = None, kind: str | None = None) -> dict[str, Any]:
    """Infrastructure bindings (P2.7) — manifestations of identities."""
    rows = _filter_rows("bindings", ("entity_id", "kind", "state"),
                        {"entity_id": entity_id, "kind": kind})
    return {"ok": True, "bindings": rows, "count": len(rows), "read_only": True}


@app.get("/api/rules")
def list_rules(enabled: int | None = None) -> dict[str, Any]:
    """Semantic automation rules (P2.8)."""
    params: dict[str, Any] = {}
    if enabled is not None:
        params["enabled"] = int(enabled)
    rows = _filter_rows("rules", ("enabled",), params)
    return {"ok": True, "rules": rows, "count": len(rows), "read_only": True}


@app.get("/api/history")
def history(revision: int | None = None) -> dict[str, Any]:
    """Time navigation (Enhancement B): without ``revision`` list revisions;
    with ``revision=N`` derive the universe at N. Read-only by construction —
    viewing history never alters history (D-7)."""
    try:
        if revision is None:
            return {"ok": True, **engine.history_index()}
        return {"ok": True, **engine.derive_history(revision)}
    except ValueError as exc:
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)


@app.get("/api/agents")
def list_agents() -> dict[str, Any]:
    """Agent profiles (Enhancement C): every Agent entity with its behavioral
    context — memory, message traffic, bindings, health, relationships."""
    agents = [e for e in db.table_rows("entities") if str(e.get("type")) == "Agent"]
    agents.sort(key=lambda e: str(e.get("id")))
    profiles: list[dict[str, Any]] = []
    for agent in agents:
        agent_id = str(agent["id"])
        memory = _filter_rows("agent_memory", ("agent_id",), {"agent_id": agent_id})
        sent = db.query_one("SELECT COUNT(*) AS n FROM messages WHERE from_agent = ?", (agent_id,)) or {"n": 0}
        received = db.query_one("SELECT COUNT(*) AS n FROM messages WHERE to_agent = ?", (agent_id,)) or {"n": 0}
        observations = _filter_rows("observations", ("observer_id",), {"observer_id": agent_id})
        bindings = _filter_rows("bindings", ("entity_id",), {"entity_id": agent_id})
        relationships = [
            r for r in db.table_rows("relationships")
            if agent_id in (str(r.get("source")), str(r.get("target")))
        ]
        profiles.append(
            {
                "entity": agent,
                "memory": memory,
                "memory_count": len(memory),
                "messages_sent": int(sent["n"]),
                "messages_received": int(received["n"]),
                "observations_recorded": len(observations),
                "bindings": bindings,
                "relationships": relationships,
            }
        )
    return {"ok": True, "agents": profiles, "count": len(profiles), "read_only": True}


# --------------------------------------------------------------------------- #
# static frontend with SPA fallback
# --------------------------------------------------------------------------- #
@app.get("/{full_path:path}")
def spa(full_path: str) -> Any:
    """Serve ``app/dist``; unknown ``/api`` paths 404, everything else falls back
    to ``index.html`` (or a build hint when the frontend has not been built)."""
    if full_path.startswith("api/") or full_path == "api":
        return JSONResponse(
            {"ok": False, "error": f"unknown endpoint: /{full_path}"},
            status_code=404,
        )
    if DIST_DIR.is_dir():
        if full_path:
            candidate = (DIST_DIR / full_path).resolve()
            try:
                candidate.relative_to(DIST_DIR.resolve())
            except ValueError:
                candidate = None  # path traversal attempt
            if candidate is not None and candidate.is_file():
                return FileResponse(candidate)
        index = DIST_DIR / "index.html"
        if index.is_file():
            return FileResponse(index)
    return JSONResponse(
        {
            "ok": False,
            "message": (
                "AETHER backend is running, but the frontend has not been built. "
                "Run `npm run build` inside the app/ directory, then reload this page."
            ),
            "hint": "cd app && npm install && npm run build",
        }
    )


def main() -> None:
    """Start the uvicorn server on the configured loopback port."""
    port = int(os.environ.get("AETHER_PORT", "8765"))
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="info")


if __name__ == "__main__":
    main()
