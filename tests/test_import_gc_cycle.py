"""Imported and local defs must not leave cyclic garbage after render."""

from __future__ import annotations

import gc
import tracemalloc

from kida import DictLoader, Environment
from kida.sandbox import SandboxedEnvironment


def _import_env(environment: type[Environment] = Environment) -> Environment:
    return environment(
        loader=DictLoader(
            {
                "lib": (
                    "{% def inner(x) %}<i>{{ x }}</i>{% end %}"
                    "{% def card(title) %}{{ inner(title) }}{% end %}"
                ),
                "page": '{% from "lib" import card %}{{ card("Hi") }}',
                "page_ctx": '{% from "lib" import card with context %}{{ card(name) }}',
                "page_ns": '{% import "lib" as ui %}{{ ui.card("Hi") }}',
                "local": '{% def card(title) %}<div>{{ title }}</div>{% end %}{{ card("Hi") }}',
            }
        )
    )


def _collect_after_renders(render, n: int = 4000) -> int:
    render()
    gc.collect()
    gc.garbage.clear()
    gc.disable()
    try:
        for _ in range(n):
            render()
        collected = gc.collect()
        assert gc.garbage == []
        return collected
    finally:
        gc.enable()
        gc.collect()


def test_from_import_render_leaves_no_cyclic_garbage() -> None:
    env = _import_env()
    page = env.get_template("page")
    assert page.render() == "<i>Hi</i>"
    collected = _collect_after_renders(page.render)
    # Before the fix this grew by about 6 cyclic objects per render.
    assert collected < 50, f"cyclic GC reclaimed {collected} objects after import renders"


def test_import_variants_and_local_defs_leave_no_cyclic_garbage() -> None:
    env = _import_env()
    for name, kwargs in (
        ("page_ctx", {"name": "Hi"}),
        ("page_ns", {}),
        ("local", {}),
    ):
        template = env.get_template(name)
        collected = _collect_after_renders(lambda t=template, k=kwargs: t.render(**k), n=2000)
        assert collected < 50, f"{name} left {collected} cyclic objects"


def test_sandboxed_from_import_render_leaves_no_cyclic_garbage() -> None:
    env = _import_env(SandboxedEnvironment)
    page = env.get_template("page")
    assert page.render() == "<i>Hi</i>"
    collected = _collect_after_renders(page.render)
    assert collected < 50, f"sandbox import renders left {collected} cyclic objects"


def test_from_import_tracemalloc_peak_stays_bounded() -> None:
    env = _import_env()
    page = env.get_template("page")
    for _ in range(50):
        page.render()
    gc.collect()
    gc.disable()
    tracemalloc.start()
    try:
        for _ in range(20000):
            page.render()
        _current, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
        gc.enable()
        gc.collect()
    # The unbroken cycle peaked near 21 MiB over 20k renders.
    assert peak < 4 * 1024 * 1024, f"import render peak RSS grew to {peak} bytes"
