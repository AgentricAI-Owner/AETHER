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

from server import config as aconfig, db, embeddings, engine, gpu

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
        },
        "sqlite_bytes": int(size),
        "storage_path": str(path),
        "revision": db.revision(),
        "uptime_seconds": round(time.monotonic() - STARTED_AT, 3),
        "version": VERSION,
    }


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
