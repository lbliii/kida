"""Per-render include lookup and imported-macro namespace caches."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from kida import DictLoader, Environment, FileSystemLoader
from kida.exceptions import ErrorCode, TemplateRuntimeError
from kida.render_context import render_context
from kida.template.render_helpers import MacroWrapper


def test_repeated_include_looks_up_each_template_once_per_render(tmp_path: Path) -> None:
    (tmp_path / "partial.html").write_text("x")
    (tmp_path / "page.html").write_text(
        "{% for i in range(20) %}{% include 'partial.html' %}{% end %}"
    )
    env = Environment(loader=FileSystemLoader(tmp_path), auto_reload=True)
    page = env.get_template("page.html")
    calls = {"n": 0}
    original = env.get_template

    def counting_get_template(name: str, *, caller: str | None = None):
        calls["n"] += 1
        return original(name, caller=caller)

    env.get_template = counting_get_template
    assert page.render() == "x" * 20
    assert calls["n"] == 1


def test_include_cache_respects_auto_reload_across_renders(tmp_path: Path) -> None:
    partial = tmp_path / "partial.html"
    partial.write_text("old")
    (tmp_path / "page.html").write_text("{% include 'partial.html' %}{% include 'partial.html' %}")
    env = Environment(loader=FileSystemLoader(tmp_path), auto_reload=True)
    page = env.get_template("page.html")
    assert page.render() == "oldold"
    partial.write_text("updated")
    os.utime(partial, None)
    assert page.render() == "updatedupdated"


def test_repeated_context_free_import_executes_once_per_render() -> None:
    calls = {"n": 0}

    def bump() -> str:
        calls["n"] += 1
        return ""

    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{{ bump() }}{% def greet() %}hi{% end %}",
                "page.html": (
                    "{% for i in range(5) %}{% from 'lib.html' import greet %}{% end %}{{ greet() }}"
                ),
            }
        )
    )
    env.globals["bump"] = bump
    assert env.get_template("page.html").render() == "hi"
    assert calls["n"] == 1


def test_with_context_import_is_not_cached() -> None:
    calls = {"n": 0}

    def bump() -> str:
        calls["n"] += 1
        return ""

    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{{ bump() }}{% def show() %}{{ label }}{% end %}",
                "page.html": (
                    "{% from 'lib.html' import show with context %}{{ show() }}"
                    "{% from 'lib.html' import show as again with context %}{{ again() }}"
                ),
            }
        )
    )
    env.globals["bump"] = bump
    assert env.get_template("page.html").render(label="z") == "zz"
    assert calls["n"] == 2


def test_import_cache_respects_auto_reload_across_renders(tmp_path: Path) -> None:
    lib = tmp_path / "lib.html"
    lib.write_text("{% def greet() %}old{% end %}")
    (tmp_path / "page.html").write_text("{% from 'lib.html' import greet %}{{ greet() }}")
    env = Environment(loader=FileSystemLoader(tmp_path), auto_reload=True)
    page = env.get_template("page.html")
    assert page.render() == "old"
    lib.write_text("{% def greet() %}updated{% end %}")
    os.utime(lib, None)
    assert page.render() == "updated"


def test_cached_import_still_detects_circular_imports() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "a.html": "{% from 'b.html' import x %}{{ x() }}",
                "b.html": "{% from 'a.html' import y %}{% def x() %}b{% end %}",
            }
        )
    )
    with pytest.raises(TemplateRuntimeError) as exc_info:
        env.get_template("a.html").render()
    assert exc_info.value.code == ErrorCode.CIRCULAR_IMPORT


def test_named_import_after_namespace_import_reuses_cached_execution() -> None:
    calls = {"n": 0}

    def bump() -> str:
        calls["n"] += 1
        return ""

    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{{ bump() }}{% def greet() %}hi{% end %}{% def wave() %}yo{% end %}",
                "page.html": (
                    "{% import 'lib.html' as lib %}{% from 'lib.html' import wave %}{{ lib.greet() }}{{ wave() }}"
                ),
            }
        )
    )
    env.globals["bump"] = bump
    assert env.get_template("page.html").render() == "hiyo"
    assert calls["n"] == 1


def test_imported_globals_remain_callable_without_macro_wrapper() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib.html": "{% def greet() %}hi{% end %}",
                "page.html": "{% import 'lib.html' as lib %}{{ lib.range(3)|list }}{{ lib.greet() }}",
            }
        )
    )
    namespace = env.get_template("page.html")._namespace
    helpers = namespace["_import_macros"]

    with render_context(template_name="page.html"):
        imported = helpers("lib.html", False, {})
    assert imported["range"] is env.globals["range"]
    assert not isinstance(imported["range"], MacroWrapper)
    assert isinstance(imported["greet"], MacroWrapper)
    assert env.get_template("page.html").render() == "[0, 1, 2]hi"


class _SignatureProbe:
    def __init__(self) -> None:
        self.inspections = 0

    @property
    def __signature__(self):
        from inspect import Signature

        self.inspections += 1
        return Signature()

    def __call__(self) -> str:
        return "ok"


def test_signature_inspection_is_cached_across_with_context_imports() -> None:
    env = Environment(loader=DictLoader({"lib": ""}))
    template = env.from_string(
        '{% from "lib" import shown with context %}'
        '{% from "lib" import shown as again with context %}'
        "{{ shown() }}{{ again() }}"
    )
    shown = _SignatureProbe()
    assert template.render(shown=shown) == "okok"
    assert shown.inspections == 1
