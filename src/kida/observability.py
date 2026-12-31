"""Structured operational logging for Kida, built on the stdlib ``logging`` module.

Loggers (all silent until the host configures logging):

- ``kida.compile``: one DEBUG record per template compile, with duration.
- ``kida.cache``: DEBUG records for template cache hits and misses
  (in-memory template cache and bytecode cache).
- ``kida.render``: one WARNING record per slow render or compile error path.

Each record carries structured fields as attributes (``kida_event``, and where
known ``template``, ``cache``, ``result``, ``duration_ms``) so a JSON formatter
or handler can emit them without parsing the message. Records never include
template source or context values; only template names and timings.

Slow-render threshold: ``KIDA_SLOW_RENDER_MS`` (milliseconds, default 100).
Slow-render logging can be turned off by setting it to ``0`` or a negative value,
and costs nothing until the host configures logging (``kida.render`` has a
handler) and the logger is at WARNING or below.
"""

from __future__ import annotations

import functools
import logging
import os
import time
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import Callable

compile_logger = logging.getLogger("kida.compile")
cache_logger = logging.getLogger("kida.cache")
render_logger = logging.getLogger("kida.render")

DEFAULT_SLOW_RENDER_MS = 100.0


def slow_render_threshold_ms() -> float:
    """Return the slow-render threshold in milliseconds."""
    raw = os.environ.get("KIDA_SLOW_RENDER_MS")
    if raw is None:
        return DEFAULT_SLOW_RENDER_MS
    try:
        return float(raw)
    except ValueError:
        return DEFAULT_SLOW_RENDER_MS


def log_compile(template: str | None, started: float, *, cached: bool = False) -> None:
    """Log a completed compile (DEBUG on ``kida.compile``)."""
    if not compile_logger.isEnabledFor(logging.DEBUG):
        return
    duration_ms = (time.perf_counter() - started) * 1000
    compile_logger.debug(
        "compiled %s in %.2f ms",
        template or "<template>",
        duration_ms,
        extra={
            "kida_event": "compile",
            "template": template,
            "duration_ms": round(duration_ms, 3),
            "bytecode_cache": cached,
        },
    )


def compile_logging_enabled() -> bool:
    return compile_logger.isEnabledFor(logging.DEBUG)


def log_cache(cache: str, result: str, template: str | None) -> None:
    """Log a cache hit or miss (DEBUG on ``kida.cache``)."""
    if not cache_logger.isEnabledFor(logging.DEBUG):
        return
    cache_logger.debug(
        "%s cache %s: %s",
        cache,
        result,
        template or "<template>",
        extra={
            "kida_event": "cache",
            "cache": cache,
            "result": result,
            "template": template,
        },
    )


def slow_render_logging_enabled() -> bool:
    """Return True when slow-render timing should run."""
    return (
        render_logger.hasHandlers()
        and render_logger.isEnabledFor(logging.WARNING)
        and slow_render_threshold_ms() > 0
    )


def log_slow_render(
    template: str | None,
    started: float,
    *,
    kind: str = "render",
    threshold: float | None = None,
) -> None:
    """Log a WARNING when a render took longer than the threshold."""
    if threshold is None:
        threshold = slow_render_threshold_ms()
    if threshold <= 0:
        return
    duration_ms = (time.perf_counter() - started) * 1000
    if duration_ms < threshold:
        return
    render_logger.warning(
        "slow %s: %s took %.1f ms (threshold %.1f ms)",
        kind,
        template or "<template>",
        duration_ms,
        threshold,
        extra={
            "kida_event": "slow_render",
            "template": template,
            "kind": kind,
            "duration_ms": round(duration_ms, 3),
            "threshold_ms": threshold,
        },
    )


def timed_render(
    kind: str,
) -> Callable[[Callable[..., str]], Callable[..., str]]:
    """Decorate a Template render method so slow calls are logged.

    The timer only runs while the host has configured logging, so the default
    (unconfigured) path adds a handler check per call and skips the clock and
    ``KIDA_SLOW_RENDER_MS`` lookup.
    """

    def decorate(func: Callable[..., str]) -> Callable[..., str]:
        @functools.wraps(func)
        def wrapper(self: Any, *args: Any, **kwargs: Any) -> str:
            if not render_logger.hasHandlers() or not render_logger.isEnabledFor(logging.WARNING):
                return func(self, *args, **kwargs)
            threshold = slow_render_threshold_ms()
            if threshold <= 0:
                return func(self, *args, **kwargs)
            started = time.perf_counter()
            try:
                return func(self, *args, **kwargs)
            finally:
                log_slow_render(
                    getattr(self, "_name", None),
                    started,
                    kind=kind,
                    threshold=threshold,
                )

        return wrapper

    return decorate
