"""Kida utilities."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kida.utils.workers import Environment as WorkerEnvironment
    from kida.utils.workers import (
        WorkloadProfile,
        WorkloadType,
        get_optimal_workers,
        get_profile,
        is_free_threading_enabled,
        should_parallelize,
    )

from kida.utils.lru_cache import LRUCache

__all__ = [
    "LRUCache",
    # Worker auto-tuning
    "WorkerEnvironment",
    "WorkloadProfile",
    "WorkloadType",
    "get_optimal_workers",
    "get_profile",
    "is_free_threading_enabled",
    "should_parallelize",
]

# Public name -> attribute on kida.utils.workers. WorkerEnvironment aliases Environment.
# Any kida.utils import runs this package init, so an eager workers import would put
# worker planning back on the basic render path.
_LAZY_WORKER_ATTRS = {
    "WorkerEnvironment": "Environment",
    "WorkloadProfile": "WorkloadProfile",
    "WorkloadType": "WorkloadType",
    "get_optimal_workers": "get_optimal_workers",
    "get_profile": "get_profile",
    "is_free_threading_enabled": "is_free_threading_enabled",
    "should_parallelize": "should_parallelize",
}


def __getattr__(name: str) -> object:
    """Resolve worker-planning exports on first access.

    The objects are the ones defined in ``kida.utils.workers``, including the
    ``WorkerEnvironment`` alias of ``Environment``.
    """
    if name == "workers":
        import importlib

        return importlib.import_module("kida.utils.workers")
    if name in _LAZY_WORKER_ATTRS:
        import importlib

        workers = importlib.import_module("kida.utils.workers")
        resolved = {public: getattr(workers, attr) for public, attr in _LAZY_WORKER_ATTRS.items()}
        globals().update(resolved)
        return resolved[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def __dir__() -> list[str]:
    """List public utilities, including worker exports that load on first access."""
    return sorted({*globals(), *__all__, "workers"})
