"""Scale seeding + latency probe for Phase 1 performance validation.

Creates N entities and N-1 chain relationships through the public API,
measuring per-batch latency.  Wipes the universe first so runs are
reproducible.

Usage:
    python scripts/scale_seed.py [entities] [--keep] [--wipe-only]
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8765/api"
GRID = 100          # entities per layout row
SPACING = 46.0      # world units between nodes


def call(path: str, method: str = "GET", body=None, timeout: float = 180.0):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        BASE + path,
        data=data,
        method=method,
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:600]
        raise SystemExit(f"HTTP {exc.code} on {method} {path}: {detail}") from exc
    return json.loads(raw or b"{}"), time.perf_counter() - started


def position(index: int) -> tuple[float, float]:
    col, row = index % GRID, index // GRID
    side = max(GRID, (index // GRID) + 1)
    half = (side - 1) * SPACING * 0.5
    return col * SPACING - half, row * SPACING - half


def main() -> int:
    target = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else 8000
    keep = "--keep" in sys.argv
    wipe_only = "--wipe-only" in sys.argv

    health, t = call("/health")
    print(f"health: revision={health.get('revision')} counts={health.get('counts')} ({t * 1000:.0f} ms)")

    universe, t = call("/universe")
    ents = universe.get("entities", [])
    rels = universe.get("relationships", [])
    print(f"universe: {len(ents)} entities / {len(rels)} relationships ({t * 1000:.0f} ms)")

    if (ents or rels) and not keep:
        ops = [
            *[{"id": r["id"], "kind": "delete_relationship", "payload": {"id": r["id"]}} for r in rels],
            *[{"id": e["id"], "kind": "delete_entity", "payload": {"id": e["id"]}} for e in ents],
        ]
        for i in range(0, len(ops), 300):
            res, t = call("/operations", "POST", ops[i:i + 300])
            if not res.get("ok"):
                raise SystemExit(f"wipe failed: {res.get('error')}")
            print(f"  wipe {i + min(300, len(ops) - i):>5}/{len(ops)}  rev={res.get('revision')}  {t * 1000:7.1f} ms")
        health, _ = call("/health")
        print(f"  after wipe: {health.get('counts')}")
    if wipe_only:
        return 0

    batch = 400
    total = 0
    slowest = 0.0
    t_seed = time.perf_counter()

    for start in range(0, target, batch):
        count = min(batch, target - start)
        ops = []
        for i in range(count):
            n = start + i
            x, y = position(n)
            ops.append({
                "id": f"ent_perf_{n:05d}",
                "kind": "create_entity",
                "payload": {
                    "id": f"ent_perf_{n:05d}",
                    "name": f"Perf Node {n}",
                    "type": "Node",
                    "state": "Healthy",
                    "metadata": {"tier": str(n % 4), "batch": str(start // batch)},
                    "x": x, "y": y,
                },
            })
        res, t = call("/operations", "POST", ops)
        if not res.get("ok"):
            raise SystemExit(f"seed failed at {start}: {res.get('error')}")
        total += count
        slowest = max(slowest, t)
        print(f"  seed {total:>5}/{target}  rev={res.get('revision')}  {t * 1000:7.1f} ms")

    for start in range(1, target, batch):
        end = min(start + batch, target)
        ops = [{
            "id": f"rel_perf_{i:05d}",
            "kind": "create_relationship",
            "payload": {
                "id": f"rel_perf_{i:05d}",
                "type": "Depends_On",
                "source": f"ent_perf_{i - 1:05d}",
                "target": f"ent_perf_{i:05d}",
            },
        } for i in range(start, end)]
        res, t = call("/operations", "POST", ops)
        if not res.get("ok"):
            raise SystemExit(f"relationship seed failed at {start}: {res.get('error')}")
        total += len(ops)
        slowest = max(slowest, t)
        print(f"  rels  {total:>5}  rev={res.get('revision')}  {t * 1000:7.1f} ms")

    elapsed = time.perf_counter() - t_seed
    health, t = call("/health")
    print(f"\nseeded in {elapsed:.1f}s (slowest batch {slowest * 1000:.0f} ms); "
          f"counts={health.get('counts')} (health read {t * 1000:.0f} ms)")

    started = time.perf_counter()
    universe, _ = call("/universe")
    print(f"GET /universe: {len(universe.get('entities', []))} entities / "
          f"{len(universe.get('relationships', []))} relationships "
          f"in {(time.perf_counter() - started) * 1000:.0f} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
