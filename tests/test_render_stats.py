"""Per-render cost counters stay opt-in, isolated, and accurate."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

from kida import DictLoader, Environment, get_render_stats, render_stats


def _component_env() -> Environment:
    return Environment(
        loader=DictLoader(
            {
                "lib.html": "{% def greet() %}hi{% end %}{% def wave() %}yo{% end %}",
                "partial.html": "X",
                "page.html": (
                    "{% from 'lib.html' import greet %}"
                    "{% from 'lib.html' import wave %}"
                    "{% include 'partial.html' %}"
                    "{% include 'partial.html' %}"
                    "{{ greet() }}{{ wave() }}"
                ),
            }
        )
    )


def test_render_stats_are_inactive_by_default() -> None:
    env = Environment()
    tmpl = env.from_string("Hello")
    assert get_render_stats() is None
    assert tmpl.render() == "Hello"
    assert get_render_stats() is None


def test_render_stats_count_imports_cache_hits_wrappers_and_includes() -> None:
    page = _component_env().get_template("page.html")
    with render_stats() as stats:
        assert page.render() == "XXhiyo"

    assert stats.imports_requested == 2
    assert stats.imports_cached == 1
    assert stats.includes_resolved == 2
    assert stats.templates_executed >= 3
    assert stats.unique_templates_executed >= 3
    assert stats.unique_templates_executed <= stats.templates_executed
    assert stats.macro_wrappers_built >= 2


def test_repeated_includes_count_executions_separately_from_unique_templates() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "partial.html": "P",
                "page.html": (
                    "{% include 'partial.html' %}"
                    "{% include 'partial.html' %}"
                    "{% include 'partial.html' %}"
                ),
            }
        )
    )
    page = env.get_template("page.html")
    with render_stats() as stats:
        assert page.render() == "PPP"
    assert stats.includes_resolved == 3
    assert stats.templates_executed == 4
    assert stats.unique_templates_executed == 2


def test_cached_import_executes_the_imported_template_once() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{% def greet() %}hi{% end %}",
                "page.html": (
                    "{% from 'lib.html' import greet %}"
                    "{% from 'lib.html' import greet as again %}"
                    "{{ greet() }}{{ again() }}"
                ),
            }
        )
    )
    page = env.get_template("page.html")
    with render_stats() as stats:
        assert page.render() == "hihi"
    assert stats.imports_requested == 2
    assert stats.imports_cached == 1
    assert stats.templates_executed == 2
    assert stats.unique_templates_executed == 2


def test_render_budget_example_holds_for_a_small_page() -> None:
    page = _component_env().get_template("page.html")
    with render_stats() as stats:
        page.render()
    assert stats.templates_executed <= 20


def test_with_context_imports_are_requested_but_not_cached() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{% def show() %}{{ label }}{% end %}",
                "page.html": (
                    "{% from 'lib.html' import show with context %}{{ show() }}"
                    "{% from 'lib.html' import show as again with context %}{{ again() }}"
                ),
            }
        )
    )
    page = env.get_template("page.html")
    with render_stats() as stats:
        assert page.render(label="z") == "zz"
    assert stats.imports_requested == 2
    assert stats.imports_cached == 0
    assert stats.macro_wrappers_built == 2


def test_cached_import_reuses_wrappers_instead_of_rebuilding() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{% def greet() %}hi{% end %}",
                "page.html": (
                    "{% for i in range(3) %}{% from 'lib.html' import greet %}{% end %}{{ greet() }}"
                ),
            }
        )
    )
    page = env.get_template("page.html")
    with render_stats() as stats:
        assert page.render() == "hi"
    assert stats.imports_requested == 3
    assert stats.imports_cached == 2
    assert stats.macro_wrappers_built == 1


def test_render_stats_are_isolated_across_threads() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "partial.html": "p",
                "one.html": "{% include 'partial.html' %}",
                "many.html": "{% for i in range(5) %}{% include 'partial.html' %}{% end %}",
            }
        )
    )
    one = env.get_template("one.html")
    many = env.get_template("many.html")
    barrier = threading.Barrier(2)

    def run(template, expected_includes: int) -> int:
        with render_stats() as stats:
            barrier.wait()
            template.render()
            return stats.includes_resolved

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(run, one, 1)
        second = pool.submit(run, many, 5)
        assert first.result() == 1
        assert second.result() == 5


def test_nested_render_stats_restore_the_outer_collector() -> None:
    tmpl = Environment().from_string("ok")
    with render_stats() as outer:
        tmpl.render()
        with render_stats() as inner:
            tmpl.render()
            tmpl.render()
        tmpl.render()
    assert inner.templates_executed == 2
    assert outer.templates_executed == 2
    assert get_render_stats() is None


def test_macro_wrapper_type_is_unchanged() -> None:
    env = Environment(loader=DictLoader({"lib.html": "{% def greet() %}hi{% end %}"}))
    page = env.from_string("{% from 'lib.html' import greet %}{{ greet() }}")
    with render_stats() as stats:
        assert page.render() == "hi"
    assert stats.macro_wrappers_built == 1
    assert stats.imports_requested == 1
