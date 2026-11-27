"""AETHER database audit — exact row counts, including test-data prefixes.

Usage:
    python scripts/db_audit.py
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

# Portable default: <repo>/data, overridable with AETHER_DATA_DIR.
_REPO_ROOT = Path(__file__).resolve().parents[1]
DB = Path(os.environ.get("AETHER_DATA_DIR", str(_REPO_ROOT / "data"))) / "aether.sqlite"


def main() -> int:
    if not DB.exists():
        print(f"no database at {DB}")
        return 1
    conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    print(f"database: {DB}")
    print(f"size: {DB.stat().st_size/1024/1024:.2f} MiB")

    print("\n-- table row counts --")
    for table in ("entities", "relationships", "states", "evolutions", "lineage",
                  "tombstones", "embeddings", "meta"):
        try:
            n = conn.execute(f"SELECT COUNT(*) AS n FROM {table}").fetchone()["n"]
        except sqlite3.Error as exc:
            n = f"error: {exc}"
        print(f"  {table:<16} {n}")

    print("\n-- test-data prefixes (contamination) --")
    for prefix in ("ent_perf_", "rel_perf_", "ent_scale_", "rel_scale_",
                   "ent_probe_", "ent_b_", "ent_alpha", "ent_beta", "ent_gateway"):
        ent = conn.execute(
            "SELECT COUNT(*) AS n FROM entities WHERE id LIKE ?", (prefix + "%",)
        ).fetchone()["n"]
        rel = conn.execute(
            "SELECT COUNT(*) AS n FROM relationships WHERE id LIKE ?", (prefix + "%",)
        ).fetchone()["n"]
        if ent or rel:
            print(f"  {prefix:<14} entities={ent:<7} relationships={rel}")

    print("\n-- entity id prefixes (top 10) --")
    rows = conn.execute(
        "SELECT substr(id, 1, instr(id, '_')) AS pfx, COUNT(*) AS n "
        "FROM entities GROUP BY pfx ORDER BY n DESC LIMIT 10"
    ).fetchall()
    for row in rows:
        print(f"  {row['pfx']:<16} {row['n']}")

    print("\n-- state values --")
    for row in conn.execute(
        "SELECT state, COUNT(*) AS n FROM entities GROUP BY state ORDER BY n DESC LIMIT 12"
    ):
        print(f"  {row['state']:<14} {row['n']}")

    rev = conn.execute("SELECT value FROM meta WHERE key='revision'").fetchone()
    print(f"\nrevision: {rev['value'] if rev else '?'}")
    conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
