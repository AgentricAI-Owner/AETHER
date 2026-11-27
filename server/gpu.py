"""CUDA/GPU compute abstraction for the AETHER semantic engine.

THIS IS THE COMPUTE LAYER, NOT THE RENDERING LAYER. Rendering acceleration
(WebGPU/WebGL) lives entirely in the frontend; nothing here touches a canvas,
framebuffer or swapchain. This module only routes semantic-engine numerics —
embedding algebra, similarity matrices, future graph/agent math — to the best
locally available backend:

    torch (CUDA)  ->  torch (CPU)  ->  numpy  ->  pure python

Every call is best-effort and offline: a missing driver, a broken ``nvidia-smi``
or an absent BLAS never raises out of :func:`detect`.
"""
from __future__ import annotations

import shutil
import subprocess
import threading
from typing import Any, Sequence

_lock = threading.Lock()
_detect_cache: dict[str, Any] | None = None


def _try_import_torch() -> Any | None:
    """Import torch if it is installed; never raises."""
    try:
        import torch  # type: ignore

        return torch
    except Exception:
        return None


def _try_import_numpy() -> Any | None:
    """Import numpy if it is installed; never raises."""
    try:
        import numpy  # type: ignore

        return numpy
    except Exception:
        return None


def _nvidia_smi(timeout: float = 3.0) -> list[dict[str, Any]]:
    """Query GPU name + total memory via ``nvidia-smi``; returns [] on any failure."""
    exe = shutil.which("nvidia-smi")
    if not exe:
        return []
    try:
        proc = subprocess.run(
            [
                exe,
                "--query-gpu=name,memory.total,driver_version",
                "--format=csv,noheader,nounits",
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except Exception:
        return []
    if proc.returncode != 0:
        return []
    devices: list[dict[str, Any]] = []
    for line in (proc.stdout or "").splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) < 2 or not parts[0]:
            continue
        device: dict[str, Any] = {"name": parts[0]}
        try:
            device["memory_total_mb"] = int(float(parts[1]))
        except ValueError:
            device["memory_total_mb"] = None
        if len(parts) > 2:
            device["driver_version"] = parts[2]
        devices.append(device)
    return devices


def detect() -> dict[str, Any]:
    """Probe the machine's local compute capabilities.

    Returns:
        ``{"cuda_available": bool, "devices": [...], "torch": None|"x.y",
        "backends": [...], "provider": "torch"|"numpy"|"none", "notes": [...]}``
        where ``cuda_available`` reflects CUDA *hardware* visibility (via torch
        or ``nvidia-smi``) and ``backends`` reflects what this process can
        actually compute on right now.
    """
    global _detect_cache
    with _lock:
        if _detect_cache is not None:
            return dict(_detect_cache)

        notes: list[str] = []
        devices: list[dict[str, Any]] = []

        torch = _try_import_torch()
        torch_version: str | None = None
        torch_cuda = False
        if torch is not None:
            try:
                torch_version = str(getattr(torch, "__version__", "unknown"))
                torch_cuda = bool(torch.cuda.is_available())
                if torch_cuda:
                    for index in range(torch.cuda.device_count()):
                        props = torch.cuda.get_device_properties(index)
                        devices.append(
                            {
                                "name": str(props.name),
                                "memory_total_mb": int(getattr(props, "total_memory", 0) // (1024 * 1024)),
                                "source": "torch",
                            }
                        )
            except Exception as exc:  # pragma: no cover - driver/ABI quirks
                notes.append(f"torch present but CUDA probe failed: {exc}")
        else:
            notes.append("torch not installed; CUDA compute unavailable to this process")

        smi_devices = _nvidia_smi()
        for dev in smi_devices:
            entry = dict(dev)
            entry["source"] = "nvidia-smi"
            if not any(d.get("name") == entry.get("name") for d in devices):
                devices.append(entry)

        cuda_hardware = torch_cuda or bool(smi_devices)
        if smi_devices and not torch_cuda:
            notes.append(
                "CUDA device detected via nvidia-smi but no CUDA compute provider; "
                "math runs on the best available CPU backend"
            )

        numpy = _try_numpy_cached()
        if torch_cuda:
            provider = "torch"
            backends = ["cuda", "cpu"]
        elif numpy is not None:
            provider = "numpy"
            backends = ["cpu"]
            notes.append("using numpy for semantic-engine compute")
        elif torch is not None:
            provider = "torch"
            backends = ["cpu"]
            notes.append("using torch (CPU) for semantic-engine compute")
        else:
            provider = "none"
            backends = ["cpu"]
            notes.append("neither numpy nor torch found; using pure-python compute")

        if not devices:
            notes.append("no GPU device reported")

        result: dict[str, Any] = {
            "cuda_available": cuda_hardware,
            "devices": devices,
            "torch": torch_version,
            "backends": backends,
            "provider": provider,
            "notes": notes,
        }
        _detect_cache = result
        return dict(result)


_numpy_cache: Any | None = None
_numpy_tried = False


def _try_numpy_cached() -> Any | None:
    """Cached numpy import attempt."""
    global _numpy_cache, _numpy_tried
    if not _numpy_tried:
        _numpy_tried = True
        _numpy_cache = _try_import_numpy()
    return _numpy_cache


def reset_cache() -> None:
    """Forget cached probes (used by tests/tools)."""
    global _detect_cache, _numpy_cache, _numpy_tried
    with _lock:
        _detect_cache = None
        _numpy_cache = None
        _numpy_tried = False


def _as_matrix(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    return [[float(v) for v in row] for row in matrix]


def _pure_matmul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    if not a:
        return []
    cols = len(b[0]) if b else 0
    out = [[0.0] * cols for _ in a]
    for i, row in enumerate(a):
        for k, value in enumerate(row):
            if value == 0.0:
                continue
            b_row = b[k]
            acc = out[i]
            for j in range(cols):
                acc[j] += value * b_row[j]
    return out


def matmul(a: Sequence[Sequence[float]], b: Sequence[Sequence[float]]) -> list[list[float]]:
    """Matrix multiply ``a @ b`` on the best available local backend.

    Semantic-engine compute only (similarity algebra, graph math) — never used
    for rendering. Falls back torch-CUDA -> numpy -> pure python.

    Raises:
        ValueError: on incompatible inner dimensions.
    """
    left = _as_matrix(a)
    right = _as_matrix(b)
    if left and not right:
        raise ValueError("matmul shape mismatch: left operand has columns, right operand is empty")
    if left and right and len(left[0]) != len(right):
        raise ValueError(f"matmul shape mismatch: {len(left[0])} x {len(right)}")

    info = detect()
    if info["provider"] == "torch":
        torch = _try_import_torch()
        if torch is not None:
            try:
                device = "cuda" if "cuda" in info["backends"] else "cpu"
                ta = torch.tensor(left, dtype=torch.float32, device=device)
                tb = torch.tensor(right, dtype=torch.float32, device=device)
                return torch.matmul(ta, tb).detach().cpu().tolist()
            except Exception:
                pass
    numpy = _try_numpy_cached()
    if numpy is not None:
        try:
            import numpy as np  # type: ignore

            return (np.asarray(left, dtype=float) @ np.asarray(right, dtype=float)).tolist()
        except Exception:
            pass
    return _pure_matmul(left, right)


def _normalize(vec: Sequence[float]) -> list[float]:
    total = sum(float(v) * float(v) for v in vec) ** 0.5
    if total <= 0.0:
        return [0.0] * len(vec)
    return [float(v) / total for v in vec]


def cosine_similarity_matrix(vectors: Sequence[Sequence[float]]) -> list[list[float]]:
    """Return the NxN cosine similarity matrix for ``vectors``.

    Rows are L2-normalized first (deterministic ordering, brute-force exact).
    Empty input yields ``[]``.
    """
    if not vectors:
        return []
    rows = [_normalize(v) for v in vectors]
    # (N x D) @ (D x N) via the routed matmul backend.
    transposed = [list(col) for col in zip(*rows)] if rows and rows[0] else []
    if not transposed:
        return [[0.0] * len(rows) for _ in rows]
    return matmul(rows, transposed)


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    """Cosine similarity of two vectors (1.0 for identical direction)."""
    if len(a) != len(b):
        raise ValueError("vectors must have equal length")
    na, nb = _normalize(a), _normalize(b)
    return float(sum(x * y for x, y in zip(na, nb)))


def vector_scores(query: Sequence[float], matrix: Sequence[Sequence[float]]) -> list[float]:
    """Score one query against every row of ``matrix`` using cosine similarity."""
    if not matrix:
        return []
    transposed = [list(col) for col in zip(*[list(r) for r in matrix])] if matrix[0] else []
    if not transposed:
        return [0.0] * len(matrix)
    return [float(v) for v in matmul([list(query)], transposed)[0]]
