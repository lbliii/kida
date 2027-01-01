"""Opt-in per-render counters for template cost budgets.

``render_stats()`` records how much work one render did: imports requested,
imports served from the per-render cache, templates executed, MacroWrappers
built, and includes resolved. Counters live on a ContextVar, so concurrent
renders never share state.

When the context manager is unused, render paths only check whether a
collector is active and skip the ContextVar lookup.

Example:
    >>> from kida import Environment, render_stats
    >>> env = Environment()
    >>> tmpl = env.from_string("Hello, {{ name }}!")
    >>> with render_stats() as stats:
    ...     tmpl.render(name="World")
    >>> assert stats.templates_executed <= 20

"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


@dataclass
class RenderStats:
    """Mutable per-render counters collected by :func:`render_stats`.

    Attributes:
        imports_requested: ``{% import %}`` / ``{% from %}`` statements executed
        imports_cached: Context-free imports served from the per-render cache
        templates_executed: Template bodies run, including includes, extends,
            and imported templates. A repeated include of the same template
            increments this once per execution.
        unique_templates_executed: Distinct template names whose bodies ran.
            Repeated includes of one partial count once here.
        macro_wrappers_built: ``MacroWrapper`` instances constructed
        includes_resolved: Successful ``{% include %}`` / ``{% embed %}`` lookups
    """

    imports_requested: int = 0
    imports_cached: int = 0
    templates_executed: int = 0
    unique_templates_executed: int = 0
    macro_wrappers_built: int = 0
    includes_resolved: int = 0
    _executed_template_names: set[str] = field(default_factory=set, repr=False, compare=False)


_render_stats: ContextVar[RenderStats | None] = ContextVar(
    "render_stats",
    default=None,
)
# Process-wide hint so unused renders skip the ContextVar lookup.
# The collector itself stays on the ContextVar; this flag is only a gate.
collectors_active = 0
_active_lock = threading.Lock()


def render_stats_active() -> bool:
    """Return True when any ``render_stats()`` collector is active."""
    return collectors_active != 0


def get_render_stats() -> RenderStats | None:
    """Return the active render stats collector, or None when unused."""
    return _render_stats.get()


def record_template_execution(name: str | None) -> None:
    """Count one template-body execution and track distinct names."""
    if collectors_active == 0:
        return
    stats = _render_stats.get()
    if stats is None:
        return
    stats.templates_executed += 1
    key = name or "<string>"
    if key not in stats._executed_template_names:
        stats._executed_template_names.add(key)
        stats.unique_templates_executed += 1


@contextmanager
def render_stats() -> Iterator[RenderStats]:
    """Collect per-render counters for the duration of the with block.

    Nested ``render_stats()`` blocks isolate their own counters. Child
    include/extends/import contexts share the collector attached to the
    parent render.

    Yields:
        The :class:`RenderStats` instance populated during renders in this block
    """
    global collectors_active
    stats = RenderStats()
    token: Token[RenderStats | None] = _render_stats.set(stats)
    with _active_lock:
        collectors_active += 1
    try:
        yield stats
    finally:
        _render_stats.reset(token)
        with _active_lock:
            collectors_active -= 1
