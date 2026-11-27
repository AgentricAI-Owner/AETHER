"""AETHER Persistence Engine — embedded SQLite store.

One module-level connection guarded by an ``RLock`` is shared by every
subsystem. All writes go through :func:`transaction`, which commits only at
the outermost level (nested transactions are supported so composite
operations such as reconstruction stay atomic).

The store is local-first: a single portable file at ``<repo>/data/aether.sqlite``
(override the directory with ``AETHER_DATA_DIR``), WAL journaling, no external
database server, no network.
"""
from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

REPO_ROOT: Path = Path(__file__).resolve().parent.parent
SCHEMA_VERSION: str = "1"

#: JSON columns per table, used by :func:`decode_row`.
JSON_FIELDS: dict[str, tuple[str, ...]] = {
    "entities": ("metadata", "representation", "lineage"),
    "relationships": ("metadata",),
    "evolutions": ("change",),
    "tombstones": ("payload",),
    "embeddings": ("vector",),
}

_SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS entities (
    id             TEXT PRIMARY KEY,
    name           TEXT,
    type           TEXT,
    purpose        TEXT,
    state          TEXT,
    metadata       TEXT,
    representation TEXT,
    lineage        TEXT,
    created_at     TEXT,
    updated_at     TEXT
);
CREATE TABLE IF NOT EXISTS relationships (
    id         TEXT PRIMARY KEY,
    type       TEXT,
    source     TEXT,
    target     TEXT,
    state      TEXT,
    metadata   TEXT,
    health     REAL,
    created_at TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS states (
    id           TEXT PRIMARY KEY,
    subject_type TEXT,
    subject_id   TEXT,
    from_state   TEXT,
    to_state     TEXT,
    reason       TEXT,
    at           TEXT
);
CREATE TABLE IF NOT EXISTS evolutions (
    id         TEXT PRIMARY KEY,
    entity_id  TEXT,
    generation INTEGER,
    change     TEXT,
    note       TEXT,
    at         TEXT
);
CREATE TABLE IF NOT EXISTS lineage (
    id        TEXT PRIMARY KEY,
    entity_id TEXT,
    phase     TEXT,
    note      TEXT,
    at        TEXT
);
CREATE TABLE IF NOT EXISTS tombstones (
    id      TEXT PRIMARY KEY,
    kind    TEXT,
    payload TEXT,
    at      TEXT
);
CREATE TABLE IF NOT EXISTS embeddings (
    subject_id TEXT PRIMARY KEY,
    dim        INTEGER,
    vector     TEXT,
    text       TEXT,
    updated_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_rel_source   ON relationships(source);
CREATE INDEX IF NOT EXISTS idx_rel_target   ON relationships(target);
CREATE INDEX IF NOT EXISTS idx_states_subj  ON states(subject_id);
CREATE INDEX IF NOT EXISTS idx_evol_entity  ON evolutions(entity_id);
CREATE INDEX IF NOT EXISTS idx_lineage_ent  ON lineage(entity_id);
CREATE INDEX IF NOT EXISTS idx_entities_nm  ON entities(name);
"""

#: Tables safe to dump wholesale via :func:`table_rows`.
KNOWN_TABLES: tuple[str, ...] = (
    "entities",
    "relationships",
    "states",
    "evolutions",
    "lineage",
    "tombstones",
    "meta",
    "embeddings",
)

_lock = threading.RLock()
_conn: sqlite3.Connection | None = None
_tls = threading.local()


# --------------------------------------------------------------------------- #
# Paths / connection
# --------------------------------------------------------------------------- #
def data_dir() -> Path:
    """Directory holding the database file (``AETHER_DATA_DIR`` override)."""
    env = os.environ.get("AETHER_DATA_DIR")
    if env:
        return Path(env)
    return REPO_ROOT / "data"


def db_path() -> Path:
    """Full path of the SQLite file backing this universe."""
    return data_dir() / "aether.sqlite"


def connection() -> sqlite3.Connection:
    """Return the shared connection, creating (and migrating) it on first use."""
    global _conn
    with _lock:
        if _conn is None:
            path = db_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(path), timeout=30.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA foreign_keys=ON")
            _conn = conn
            _initialize(conn)
        return _conn


def _initialize(conn: sqlite3.Connection) -> None:
    """Create the schema if absent and seed identity meta keys."""
    with _lock:
        conn.executescript(_schema_sql())
        seed: dict[str, str] = {
            "schema_version": SCHEMA_VERSION,
            "revision": "0",
            "created_at": now(),
            "universe_id": new_id("uni"),
        }
        for key, value in seed.items():
            conn.execute("INSERT OR IGNORE INTO meta(key, value) VALUES (?, ?)", (key, value))
        conn.commit()


def _schema_sql() -> str:
    return _SCHEMA


def close() -> None:
    """Close the shared connection (safe to call repeatedly)."""
    global _conn
    with _lock:
        if _conn is not None:
            try:
                _conn.commit()
                _conn.close()
            finally:
                _conn = None


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def now() -> str:
    """Current UTC time as ISO-8601 with a ``Z`` suffix."""
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def new_id(prefix: str) -> str:
    """Generate a stable-looking, unique id such as ``ent_9f2c...`` (16 hex chars)."""
    return f"{prefix}_{uuid.uuid4().hex[:16]}"


def dumps(value: Any) -> str:
    """Deterministic JSON encoding for stored columns."""
    return json.dumps(value, separators=(",", ":"), sort_keys=True, ensure_ascii=False)


def loads(raw: Any, default: Any = None) -> Any:
    """Parse a JSON column, returning ``default`` when null/corrupt."""
    if raw is None or raw == "":
        return default
    if isinstance(raw, (dict, list)):
        return raw
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return default


def decode_row(table: str, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    """Convert a raw row into a plain dict, parsing that table's JSON columns."""
    data = dict(row)
    for field in JSON_FIELDS.get(table, ()):
        if field in data:
            data[field] = loads(data[field], default=None)
    return data


def query(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    """Run a SELECT and return plain dicts."""
    conn = connection()
    with _lock:
        rows = conn.execute(sql, params).fetchall()
    return [dict(r) for r in rows]


def query_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    """Run a SELECT and return the first row as a dict, or None."""
    rows = query(sql, params)
    return rows[0] if rows else None


def execute(sql: str, params: tuple[Any, ...] = ()) -> sqlite3.Cursor:
    """Run a write statement inside the caller's transaction."""
    conn = connection()
    with _lock:
        return conn.execute(sql, params)


@contextmanager
def transaction() -> Iterator[sqlite3.Connection]:
    """Commit at the outermost level, roll back on error; re-entrant per thread."""
    conn = connection()
    with _lock:
        nested = bool(getattr(_tls, "in_txn", False))
        if not nested:
            _tls.in_txn = True
        try:
            yield conn
            if not nested:
                conn.commit()
        except BaseException:
            if not nested:
                conn.rollback()
            raise
        finally:
            if not nested:
                _tls.in_txn = False


# --------------------------------------------------------------------------- #
# Meta / revision
# --------------------------------------------------------------------------- #
def meta_get(key: str) -> str | None:
    """Read a ``meta`` value."""
    row = query_one("SELECT value FROM meta WHERE key = ?", (key,))
    return row["value"] if row else None


def revision() -> int:
    """Current universe revision (bumped on every mutation)."""
    try:
        return int(meta_get("revision") or "0")
    except (TypeError, ValueError):
        return 0


def bump_revision() -> int:
    """Increment and persist the revision; returns the new value."""
    with _lock:
        current = revision()
        nxt = current + 1
        execute(
            "INSERT INTO meta(key, value) VALUES('revision', ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (str(nxt),),
        )
        return nxt


def counts() -> dict[str, int]:
    """Row counts for the core tables."""
    out: dict[str, int] = {}
    for table in ("entities", "relationships", "states", "evolutions", "lineage"):
        row = query_one(f"SELECT COUNT(*) AS n FROM {table}")
        out[table] = int(row["n"]) if row else 0
    return out


def table_rows(table: str) -> list[dict[str, Any]]:
    """Return every decoded row of a known table (deterministic id order)."""
    if table not in KNOWN_TABLES:
        raise ValueError(f"unknown table: {table}")
    rows = query(f"SELECT * FROM {table} ORDER BY rowid")
    return [decode_row(table, r) for r in rows]
