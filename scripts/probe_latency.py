"""Micro-benchmark: per-op latency of POST /api/operations (create_entity)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:8765/api"


def post(ops, timeout=120.0):
    req = urllib.request.Request(
        BASE + "/operations",
        data=json.dumps(ops).encode(),
        method="POST",
        headers={"Content-Type": "application/json"},
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        payload = json.loads(exc.read())
    return time.perf_counter() - started, payload


def main() -> None:
    for i in range(4):
        dt, res = post([{
            "id": f"ent_probe_{i}",
            "kind": "create_entity",
            "payload": {"name": f"Probe {i}", "x": float(i * 12), "y": 0.0},
        }])
        print(f"single create {dt * 1000:9.1f} ms  ok={res.get('ok')} "
              f"rev={res.get('revision')} err={res.get('error')}")

    batch = [{
        "id": f"ent_b_{i}",
        "kind": "create_entity",
        "payload": {"name": f"Batch {i}", "x": float(i * 12), "y": 40.0},
    } for i in range(50)]
    dt, res = post(batch)
    print(f"batch of 50   {dt * 1000:9.1f} ms  ok={res.get('ok')} rev={res.get('revision')}")


if __name__ == "__main__":
    main()
