"""Configuration loader for AETHER.

Reads ``config/aether.json`` relative to the repository root (resolved from
this file's location) and deep-merges it over built-in defaults so the engine
stays fully functional when the file is missing or only partially written.

Environment overrides:
    AETHER_CONFIG   absolute or repo-relative path to an alternate JSON file.
"""
from __future__ import annotations

import copy
import json
import os
import threading
from pathlib import Path
from typing import Any

REPO_ROOT: Path = Path(__file__).resolve().parent.parent

#: Built-in defaults; ``config/aether.json`` is merged on top of these.
DEFAULTS: dict[str, Any] = {
    "primitives": [
        "Identity",
        "Relationship",
        "State",
        "Evolution",
        "Persistence",
    ],
    "relationship_types": [
        "Connected_To",
        "Depends_On",
        "Communicates_With",
        "Hosts",
        "Contains",
        "Uses",
        "Owns",
        "Reports_To",
        "Creates",
        "Observes",
        "Extends",
        # Phase 2 behavioral relationship types (P2.2)
        "Protects",
        "Maintains",
        "Triggers",
        "Learns_From",
        "Delegates_To",
        "Coordinates_With",
        "Governs",
        "Monitors",
        "Reconstructs",
    ],
    "states": [
        "Active",
        "Inactive",
        "Learning",
        "Rebuilding",
        "Healthy",
        "Failed",
        "Corrupted",
        "Evolving",
        "Unknown",
        # Phase 2 semantic health states (Enhancement D)
        "Degraded",
        "Warning",
        "Recovering",
        "Reconstructed",
    ],
    # Phase 2 semantic health vocabulary — health states influence behavior.
    "health_states": [
        "Healthy",
        "Degraded",
        "Warning",
        "Failed",
        "Recovering",
        "Reconstructed",
    ],
    # Phase 2 infrastructure binding kinds (P2.7) — bindings are manifestations.
    "binding_kinds": [
        "host",
        "service",
        "process",
        "endpoint",
    ],
    "state_colors": {
        "Active": "#22c55e",
        "Inactive": "#64748b",
        "Learning": "#38bdf8",
        "Rebuilding": "#f59e0b",
        "Healthy": "#10b981",
        "Failed": "#ef4444",
        "Corrupted": "#a855f7",
        "Evolving": "#f97316",
        "Unknown": "#94a3b8",
        "Degraded": "#f59e0b",
        "Warning": "#eab308",
        "Recovering": "#14b8a6",
        "Reconstructed": "#818cf8",
    },
    "relationship_colors": {
        "Connected_To": "#60a5fa",
        "Depends_On": "#f472b6",
        "Communicates_With": "#2dd4bf",
        "Hosts": "#a78bfa",
        "Contains": "#38bdf8",
        "Uses": "#facc15",
        "Owns": "#fb923c",
        "Reports_To": "#f87171",
        "Creates": "#4ade80",
        "Observes": "#94a3b8",
        "Extends": "#c084fc",
        "Protects": "#22d3ee",
        "Maintains": "#a3e635",
        "Triggers": "#f43f5e",
        "Learns_From": "#38bdf8",
        "Delegates_To": "#fb923c",
        "Coordinates_With": "#2dd4bf",
        "Governs": "#eab308",
        "Monitors": "#34d399",
        "Reconstructs": "#818cf8",
    },
    "default_entity_types": [
        "Node",
        "Server",
        "Database",
        "Agent",
        "Human",
        "Workflow",
        "Organization",
        "Service",
        "Knowledge",
        "Infrastructure",
    ],
    "embedding_dim": 64,
}

_lock = threading.Lock()
_cache: dict[str, Any] | None = None


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Return ``base`` recursively overlaid with ``override`` (new dict)."""
    merged: dict[str, Any] = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = copy.deepcopy(value)
    return merged


def config_path() -> Path:
    """Resolve the configuration file path (env override supported)."""
    env = os.environ.get("AETHER_CONFIG")
    if env:
        path = Path(env)
        return path if path.is_absolute() else REPO_ROOT / path
    return REPO_ROOT / "config" / "aether.json"


def load_config(path: Path | str | None = None, *, refresh: bool = False) -> dict[str, Any]:
    """Load the effective configuration as a plain JSON-serializable dict.

    Args:
        path: Optional explicit file; defaults to ``AETHER_CONFIG`` or
            ``config/aether.json`` relative to the repo root.
        refresh: When True (and ``path`` is None) the cached copy is discarded.

    Returns:
        A deep copy of defaults merged with whatever the file provides.
    """
    global _cache
    with _lock:
        if path is None and _cache is not None and not refresh:
            return copy.deepcopy(_cache)

        file_path = Path(path) if path is not None else config_path()
        data: dict[str, Any] = {}
        if file_path.is_file():
            try:
                parsed = json.loads(file_path.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    data = parsed
            except (OSError, json.JSONDecodeError):
                data = {}

        merged = _deep_merge(DEFAULTS, data)
        # A file that lists zero primitives would brick the engine; enforce Core Five.
        if not isinstance(merged.get("primitives"), list) or len(merged["primitives"]) != 5:
            merged["primitives"] = list(DEFAULTS["primitives"])
        if path is None:
            _cache = merged
        return copy.deepcopy(merged)


def get_config() -> dict[str, Any]:
    """Return the cached effective configuration."""
    return load_config()


def reload_config() -> dict[str, Any]:
    """Force a re-read of the configuration file."""
    return load_config(refresh=True)


def primitives() -> list[str]:
    """The five immutable primitives (Identity, Relationship, State, Evolution, Persistence)."""
    return list(get_config()["primitives"])


def relationship_types() -> list[str]:
    """Configured, extensible relationship type vocabulary."""
    return list(get_config()["relationship_types"])


def states() -> list[str]:
    """Configured built-in state vocabulary (custom states remain allowed)."""
    return list(get_config()["states"])
