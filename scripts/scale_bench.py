"""AETHER scale benchmark — insertion throughput, DB growth, API responsiveness.

Runs entirely against the public HTTP API while a background probe measures
/api/health and /api/universe latency *during* the write load.  This is the
instrumented answer to "does a bulk write monopolise the server?".

Usage:
    python scripts/scale_bench.py [1000 2500 5000 10000] [--keep]
"""

from __future__ import annotations

import json
import os
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

BASE = "http://127.0.0.1:8765/api"
# Portable default: <repo>/data, overridable with AETHER_DATA_DIR.
DB = Path(os.environ.get("AETHER_DATA_DIR", str(Path(__file__).resolve().parents[1] / "data"))) / "aether.sqlite"
BATCH = 400
GRID = 100
SPACING = 46.0


def request(path: str, method: str = "GET", body=None, timeout: float = 60.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path, data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        payload = json.loads(exc.read() or b"{}")
    return payload, (time.perf_counter() - started) * 1000.0


class Probe(threading.Thread):
    """Polls an endpoint continuously and records latency samples."""

    def __init__(self, path: str, interval: float = 0.1):
        super().__init__(daemon=True)
        self.path = path
        self.interval = interval
        self.samples: list[float] = []
        self.errors = 0
        self.stop_flag = threading.Event()

    def run(self) -> None:
        while not self.stop_flag.is_set():
            try:
                _, ms = request(self.path, timeout=10.0)
                self.samples.append(ms)
            except Exception:
                self.errors += 1
            time.sleep(self.interval)

    def report(self) -> str:
        if not self.samples:
            return f"{self.path}: no samples ({self.errors} errors)"
        ordered = sorted(self.samples)
        p50 = statistics.median(ordered)
        p95 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.95))]
        return (
            f"{self.path}: n={len(ordered)} p50={p50:.1f}ms p95={p95:.1f}ms "
            f"max={max(ordered):.1f}ms errors={self.errors}"
        )


def db_size() -> int:
    total = 0
    for suffix in ("", "-wal", "-shm"):
        p = DB.with_name(DB.name + suffix)
        if p.exists():
            total += p.stat().st_size
    return total


def position(index: int) -> tuple[float, float]:
    col, row = index % GRID, index // GRID
    side = max(GRID, (index // GRID) + 1)
    half = (side - 1) * SPACING * 0.5
    return col * SPACING - half, row * SPACING - half


def wipe() -> None:
    universe, _ = request("/universe")
    entities = universe.get("entities", [])
    relationships = universe.get("relationships", [])
    ops = [
        *[{"id": r["id"], "kind": "delete_relationship", "payload": {"id": r["id"]}} for r in relationships],
        *[{"id": e["id"], "kind": "delete_entity", "payload": {"id": e["id"]}} for e in entities],
    ]
    for i in range(0, len(ops), 300):
        request("/operations", "POST", ops[i:i + 300])


def seed(target: int) -> float:
    """Insert target entities + target-1 relationships; return wall seconds."""
    started = time.perf_counter()
    for start in range(0, target, BATCH):
        count = min(BATCH, target - start)
        ops = []
        for i in range(count):
            n = start + i
            x, y = position(n)
            ops.append({
                "id": f"ent_scale_{n:05d}",
                "kind": "create_entity",
                "payload": {
                    "id": f"ent_scale_{n:05d}",
                    "name": f"Scale Node {n}",
                    "type": "Node",
                    "state": "Healthy",
                    "metadata": {"tier": str(n % 4)},
                    "x": x, "y": y,
                },
            })
        request("/operations", "POST", ops)
    for start in range(1, target, BATCH):
        end = min(start + BATCH, target)
        ops = [{
            "id": f"rel_scale_{i:05d}",
            "kind": "create_relationship",
            "payload": {
                "id": f"rel_scale_{i:05d}",
                "type": "Depends_On",
                "source": f"ent_scale_{i - 1:05d}",
                "target": f"ent_scale_{i:05d}",
            },
        } for i in range(start, end)]
        request("/operations", "POST", ops)
    return time.perf_counter() - started


def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    keep = "--keep" in sys.argv
    sizes = [int(a) for a in args] or [1000, 2500, 5000, 10000]

    print(f"db: {DB}  ({db_size()/1024/1024:.1f} MiB)")
    print(f"{'entities':>9} {'insert_s':>9} {'ops/s':>8} {'db_MiB':>8}  health / universe latency during load")
    print("-" * 100)

    for size in sizes:
        if not keep:
            wipe()
        before = db_size()
        health_probe = Probe("/health")
        universe_probe = Probe("/universe")
        health_probe.start()
        universe_probe.start()
        elapsed = seed(size)
        health_probe.stop_flag.set()
        universe_probe.stop_flag.set()
        health_probe.join(timeout=5)
        universe_probe.join(timeout=5)
        after = db_size()
        ops = size * 2 - 1
        print(
            f"{size:>9} {elapsed:>9.2f} {ops/elapsed:>8.0f} {after/1024/1024:>8.1f}  "
            f"{health_probe.report()}"
        )
        print(f"{'':>9} {'':>9} {'':>8} {'':>8}  {universe_probe.report()}")

    health, ms = request("/health")
    print(f"\nfinal health ({ms:.0f} ms): {json.dumps(health.get('counts'))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
