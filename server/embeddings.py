"""Local-first vector embedding subsystem for AETHER.

Provider order (all offline):

1. **Ollama** on the loopback interface (``AETHER_OLLAMA_URL``, default
   ``http://127.0.0.1:11434``) — a *local* service, never a cloud endpoint.
   Every call is bounded by ``AETHER_EMBED_TIMEOUT`` (default 2.5s) and a
   circuit breaker: a cold or absent Ollama falls back to the offline
   provider after one bounded attempt and is not retried for
   ``AETHER_EMBED_RETRY`` seconds (default 600), so no operation batch can be
   stalled by inference. Set ``AETHER_EMBED_PROVIDER=local`` to skip Ollama
   entirely.
2. **local-hash** — a deterministic, process-independent hashed
   bag-of-tokens embedding (sha256-based indexing, L2-normalized). Identical
   input text always yields an identical vector, on any machine, in any
   process, with zero dependencies.

Vectors are persisted in the ``embeddings`` table and searched brute-force
through :mod:`server.gpu` (the semantic compute layer, not the render layer).
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from typing import Any

from server import db, gpu

DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"
DEFAULT_MODEL = "nomic-embed-text"
_PROBE_TTL_SECONDS = 15.0
#: Wall-clock budget for one Ollama round-trip. A cold model can take tens of
#: seconds to answer, and an operation batch must never wait on it.
OLLAMA_DEADLINE_SECONDS = float(os.environ.get("AETHER_EMBED_TIMEOUT", "2.5") or 2.5)
#: How long a failed/slow Ollama attempt disables the provider before retrying.
CIRCUIT_SECONDS = float(os.environ.get("AETHER_EMBED_RETRY", "600") or 600)

_lock = threading.Lock()
_probe: dict[str, Any] = {"at": 0.0, "ok": False, "models": []}
_circuit: dict[str, Any] = {"at": 0.0, "reason": ""}
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_MAX_TEXT = 4000
_MAX_BATCH = 256


def provider_mode() -> str:
    """Active provider mode: ``"auto"`` (default) or ``"local"``.

    ``auto`` tries the local Ollama service first and degrades to the
    deterministic offline hash embedding as soon as Ollama is slow or absent.
    Set ``AETHER_EMBED_PROVIDER=local`` to never touch the network at all.
    """
    raw = (os.environ.get("AETHER_EMBED_PROVIDER") or "auto").strip().lower()
    if raw in ("local", "local-hash", "hash", "off", "none", "0", "false"):
        return "local"
    return "auto"


def _with_deadline(fn: Any, seconds: float) -> Any:
    """Run ``fn`` in a daemon thread and abandon it after ``seconds``.

    ``urllib`` socket timeouts do not bound a response that trickles in, so the
    budget is enforced here: the caller resumes immediately and the abandoned
    call finishes (or dies) in the background.
    """
    box: list[Any] = []
    errors: list[BaseException] = []

    def runner() -> None:
        try:
            box.append(fn())
        except BaseException as exc:  # noqa: BLE001 - re-raised in the caller
            errors.append(exc)

    thread = threading.Thread(target=runner, daemon=True, name="aether-embed")
    thread.start()
    thread.join(max(0.05, seconds))
    if thread.is_alive():
        raise TimeoutError(f"ollama call exceeded {seconds:g}s deadline")
    if errors:
        raise errors[0]
    return box[0] if box else None


def _circuit_open() -> bool:
    with _lock:
        since = time.monotonic() - float(_circuit["at"])
        return bool(_circuit["at"]) and since < CIRCUIT_SECONDS


def _trip(reason: Any) -> None:
    """Open the circuit: stop calling Ollama for ``CIRCUIT_SECONDS``."""
    with _lock:
        _circuit.update({"at": time.monotonic(), "reason": str(reason)[:200]})


def _reset_circuit() -> None:
    with _lock:
        _circuit.update({"at": 0.0, "reason": ""})


def ollama_url() -> str:
    """Base URL of the local Ollama service."""
    return os.environ.get("AETHER_OLLAMA_URL", DEFAULT_OLLAMA_URL).rstrip("/")


def embed_model() -> str:
    """Embedding model name requested from Ollama."""
    return os.environ.get("AETHER_EMBED_MODEL", DEFAULT_MODEL)


def embedding_dim() -> int:
    """Vector dimensionality from configuration (``embedding_dim``)."""
    try:
        return int(_read_config().get("embedding_dim") or 64)
    except Exception:
        return 64


_config_cache: dict[str, Any] | None = None


def _read_config() -> dict[str, Any]:
    global _config_cache
    if _config_cache is None:
        from server import config as aconfig

        _config_cache = aconfig.get_config()
    return _config_cache


def _http_json(url: str, payload: dict[str, Any] | None = None, timeout: float = 1.5) -> Any:
    """POST/GET JSON over urllib with a short timeout; raises on any failure."""
    data = None
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - loopback only
        raw = response.read()
    return json.loads(raw.decode("utf-8"))


def probe_ollama(force: bool = False) -> dict[str, Any]:
    """Check the local Ollama service (cached for ~15s).

    Returns:
        ``{"available": bool, "url": str, "models": [str]}``
    """
    now = time.monotonic()
    with _lock:
        if not force and now - float(_probe["at"]) < _PROBE_TTL_SECONDS:
            return {"available": bool(_probe["ok"]), "url": ollama_url(), "models": list(_probe["models"])}
    available = False
    models: list[str] = []
    try:
        tags = _with_deadline(
            lambda: _http_json(f"{ollama_url()}/api/tags", timeout=OLLAMA_DEADLINE_SECONDS),
            OLLAMA_DEADLINE_SECONDS,
        )
        raw_models = tags.get("models") if isinstance(tags, dict) else None
        if isinstance(raw_models, list):
            models = [str(m.get("name")) for m in raw_models if isinstance(m, dict) and m.get("name")]
        available = True
    except Exception:
        available = False
        models = []
    with _lock:
        _probe.update({"at": now, "ok": available, "models": models})
    return {"available": available, "url": ollama_url(), "models": models}


def _tokens(text: str) -> list[str]:
    lowered = text.lower()
    base = _TOKEN_RE.findall(lowered)
    # Bigrams add phrase sensitivity without losing determinism.
    bigrams = [f"{a}_{b}" for a, b in zip(base, base[1:])]
    return base + bigrams


def hash_embed(text: str, dim: int) -> list[float]:
    """Deterministic hashed bag-of-tokens embedding, L2-normalized.

    Uses sha256 (never Python's randomized ``hash()``) so the same text maps to
    the same vector in every process and on every machine.
    """
    vector = [0.0] * max(1, int(dim))
    for token in _tokens(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:8], "big") % len(vector)
        sign = 1.0 if digest[8] % 2 == 0 else -1.0
        vector[index] += sign
    magnitude = sum(v * v for v in vector) ** 0.5
    if magnitude <= 0.0:
        vector[0] = 1.0
        magnitude = 1.0
    return [v / magnitude for v in vector]


def _ollama_embed(texts: list[str], dim: int) -> list[list[float]] | None:
    """Embed every text through Ollama; None when unusable.

    Tries the batch endpoint (``/api/embed``) first — one round-trip for the
    whole list — then falls back to one prompt per text.
    """
    model = embed_model()
    if 0 < len(texts) <= _MAX_BATCH:
        try:
            reply = _http_json(
                f"{ollama_url()}/api/embed",
                {"model": model, "input": list(texts)},
                timeout=OLLAMA_DEADLINE_SECONDS,
            )
            vectors = reply.get("embeddings") if isinstance(reply, dict) else None
            if (
                isinstance(vectors, list)
                and len(vectors) == len(texts)
                and all(isinstance(v, list) and v for v in vectors)
            ):
                return [[float(v) for v in row] for row in vectors]
        except Exception:
            pass  # older Ollama has no /api/embed — fall through

    out = []
    for text in texts:
        try:
            reply = _http_json(
                f"{ollama_url()}/api/embeddings",
                {"model": model, "prompt": text[:_MAX_TEXT]},
                timeout=OLLAMA_DEADLINE_SECONDS,
            )
            vector = reply.get("embedding") if isinstance(reply, dict) else None
            if not isinstance(vector, list) or not vector:
                return None
            out.append([float(v) for v in vector])
        except Exception:
            return None
    return out


def embed(texts: list[str]) -> dict[str, Any]:
    """Embed a list of texts.

    Returns:
        ``{"embeddings": [[float, ...], ...], "dim": int, "provider": str}``
        where provider is ``"ollama:<model>"`` or ``"local-hash"``.

    The Ollama path is bounded by ``OLLAMA_DEADLINE_SECONDS`` and guarded by a
    circuit breaker: one slow or failed attempt falls back to the deterministic
    offline embedding immediately and suppresses further attempts for
    ``CIRCUIT_SECONDS``, so callers are never stalled by a cold model.
    """
    if not isinstance(texts, list):
        raise ValueError("texts must be a list of strings")
    clean = [t if isinstance(t, str) else str(t) for t in texts]
    dim = embedding_dim()

    if provider_mode() == "auto" and not _circuit_open():
        try:
            vectors = _with_deadline(
                lambda: _ollama_embed(clean, dim),
                OLLAMA_DEADLINE_SECONDS,
            )
            if vectors is not None:
                if len(vectors) != len(clean):  # pragma: no cover - defensive
                    raise ValueError("ollama returned the wrong number of vectors")
                _reset_circuit()
                if vectors:
                    dim = len(vectors[0])
                return {"embeddings": vectors, "dim": dim, "provider": f"ollama:{embed_model()}"}
        except Exception as exc:  # noqa: BLE001 - any failure means "go offline"
            _trip(exc)

    vectors = [hash_embed(t, dim) for t in clean]
    return {"embeddings": vectors, "dim": dim, "provider": "local-hash"}


# --------------------------------------------------------------------------- #
# Vector index
# --------------------------------------------------------------------------- #
def upsert_embedding(subject_id: str, vector: list[float], text: str) -> None:
    """Persist (or replace) the embedding for ``subject_id``."""
    now = db.now()
    with db.transaction():
        db.execute(
            "INSERT INTO embeddings(subject_id, dim, vector, text, updated_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(subject_id) DO UPDATE SET dim=excluded.dim, vector=excluded.vector, "
            "text=excluded.text, updated_at=excluded.updated_at",
            (subject_id, len(vector), db.dumps(vector), text, now),
        )


def get_embedding(subject_id: str) -> dict[str, Any] | None:
    """Fetch one stored embedding row (vector decoded to a list)."""
    row = db.query_one("SELECT * FROM embeddings WHERE subject_id = ?", (subject_id,))
    return db.decode_row("embeddings", row) if row else None


def vector_search(query: str, k: int = 5) -> list[dict[str, Any]]:
    """Brute-force cosine search over stored embeddings.

    Args:
        query: Free-text query (embedded with the active provider).
        k: Maximum number of hits to return.

    Returns:
        List of ``{"subject_id", "score", "text"}`` sorted by descending score,
        ties broken by ``subject_id`` for determinism.
    """
    rows = db.query("SELECT subject_id, vector, text FROM embeddings")
    if not rows:
        return []
    try:
        query_vector = embed([query])["embeddings"][0]
    except Exception:
        return []
    matrix: list[list[float]] = []
    keep: list[dict[str, Any]] = []
    for row in rows:
        vector = db.loads(row["vector"], default=None)
        if not isinstance(vector, list) or not vector:
            continue
        matrix.append([float(v) for v in vector])
        keep.append({"subject_id": row["subject_id"], "text": row.get("text") or ""})
    if not matrix:
        return []
    if len(query_vector) != len(matrix[0]):
        # Stored vectors from a different provider/dim are skipped, not fatal.
        query_vector = hash_embed(query, len(matrix[0]))
    scores = gpu.vector_scores(query_vector, matrix)
    ranked = sorted(
        (
            {"subject_id": keep[i]["subject_id"], "score": round(float(scores[i]), 6), "text": keep[i]["text"]}
            for i in range(len(keep))
        ),
        key=lambda item: (-item["score"], item["subject_id"]),
    )
    return ranked[: max(0, int(k))]
