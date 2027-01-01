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


def test_compiled_imported_macros_skip_inspect_signature(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Compiled macros reuse a code object, so wrapping must not inspect signatures."""
    import kida.template.render_helpers as render_helpers

    inspected_macros: list[object] = []
    real_signature = render_helpers.inspect.signature

    def counting_signature(obj: object, *args: object, **kwargs: object):
        code = getattr(obj, "__code__", None)
        if code is not None and "_outer_ctx" in getattr(code, "co_varnames", ()):
            inspected_macros.append(obj)
        return real_signature(obj, *args, **kwargs)

    monkeypatch.setattr(render_helpers.inspect, "signature", counting_signature)

    defs = "\n".join(f"{{% def m{i}() %}}{i}{{% end %}}" for i in range(20))
    imports = "".join(f"{{% from 'lib.html' import m{i} %}}{{{{ m{i}() }}}}" for i in range(20))
    env = Environment(loader=DictLoader({"lib.html": defs, "page.html": imports}))
    page = env.get_template("page.html")
    expected = "".join(str(i) for i in range(20))
    assert page.render() == expected
    assert page.render() == expected
    assert inspected_macros == []


def test_macro_wrapper_reuses_cached_needs_outer_ctx() -> None:
    from kida.template.render_helpers import _make_macro_wrapper

    def needs_outer(_outer_ctx=None) -> str:
        return "injected" if _outer_ctx is not None else "missing"

    with render_context(template_name="page.html"):
        inner = _make_macro_wrapper(
            needs_outer,
            "lib.html",
            None,
            defining_namespace={"from": "lib"},
        )
        wrapped_again = _make_macro_wrapper(
            inner,
            "lib.html",
            None,
            defining_namespace={"from": "lib"},
        )
        assert inner._needs_outer_ctx is True
        assert wrapped_again._needs_outer_ctx is True
        assert wrapped_again() == "injected"


def test_var_keyword_callable_does_not_receive_outer_ctx() -> None:
    from kida.template.render_helpers import _make_macro_wrapper

    seen: dict[str, object] = {}

    def collector(**kwargs: object) -> str:
        seen.update(kwargs)
        return "ok"

    with render_context(template_name="page.html"):
        wrapper = _make_macro_wrapper(
            collector,
            "lib.html",
            None,
            defining_namespace={"from": "lib"},
        )
        assert wrapper._needs_outer_ctx is False
        assert wrapper() == "ok"
    assert seen == {}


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


def _force_shared_id(monkeypatch: pytest.MonkeyPatch, *targets: object) -> None:
    """Make selected objects report the same ``id()`` without disturbing others."""
    real_id = id
    shared = 1

    def fake_id(obj: object) -> int:
        for target in targets:
            if obj is target:
                return shared
        return real_id(obj)

    monkeypatch.setattr("builtins.id", fake_id)


def test_macro_signature_cache_ignores_reused_callable_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A colliding ``id()`` must not reuse another callable's cached signature."""
    from kida.template.render_helpers import _make_macro_wrapper

    def needs_outer(_outer_ctx=None) -> str:
        return "injected" if _outer_ctx is not None else "missing"

    def plain() -> str:
        return "plain"

    _force_shared_id(monkeypatch, needs_outer, plain)

    with render_context(template_name="page.html"):
        needs_wrapper = _make_macro_wrapper(
            needs_outer,
            "lib.html",
            None,
            defining_namespace={"from": "lib"},
        )
        plain_wrapper = _make_macro_wrapper(plain, "lib.html", None)
        assert needs_wrapper._needs_outer_ctx is True
        assert plain_wrapper._needs_outer_ctx is False
        assert needs_wrapper() == "injected"
        assert plain_wrapper() == "plain"

        reverse_plain = _make_macro_wrapper(plain, "lib.html", None)
        reverse_needs = _make_macro_wrapper(
            needs_outer,
            "lib.html",
            None,
            defining_namespace={"from": "lib"},
        )
        assert reverse_plain._needs_outer_ctx is False
        assert reverse_needs._needs_outer_ctx is True
        assert reverse_plain() == "plain"
        assert reverse_needs() == "injected"


def test_macro_signature_cache_survives_dropped_lambdas_in_one_render() -> None:
    """Dropping wrapped lambdas during a render must not leak signatures."""
    from kida.template.render_helpers import _make_macro_wrapper

    with render_context(template_name="page.html"):
        for index in range(50):

            def needs_outer(_outer_ctx=None, *, _index: int = index) -> str:
                return f"needs-{_index}" if _outer_ctx is not None else "missing"

            wrapper = _make_macro_wrapper(
                needs_outer,
                "lib.html",
                None,
                defining_namespace={"i": index},
            )
            assert wrapper._needs_outer_ctx is True
            assert wrapper() == f"needs-{index}"
            del needs_outer
            del wrapper

            def plain(*, _index: int = index) -> str:
                return f"plain-{_index}"

            wrapper = _make_macro_wrapper(plain, "lib.html", None)
            assert wrapper._needs_outer_ctx is False
            assert wrapper() == f"plain-{index}"
            del plain
            del wrapper


class _UnhashableCallable:
    def __eq__(self, other: object) -> bool:
        return self is other

    def __call__(self) -> str:
        return "unhashable"


def test_unhashable_imported_callable_still_wraps() -> None:
    from kida.template.render_helpers import _make_macro_wrapper

    target = _UnhashableCallable()
    with render_context(template_name="page.html"):
        wrapper = _make_macro_wrapper(target, "lib.html", None)
        assert wrapper._needs_outer_ctx is False
        assert wrapper() == "unhashable"


def test_template_lookup_cache_ignores_reused_environment_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A colliding environment ``id()`` must not reuse another env's template."""
    from kida.template.render_helpers import make_render_helpers

    env_a = Environment(loader=DictLoader({"partial.html": "from-a"}))
    env_b = Environment(loader=DictLoader({"partial.html": "from-b"}))
    _force_shared_id(monkeypatch, env_a, env_b)
    helpers_a = make_render_helpers(lambda: env_a)
    helpers_b = make_render_helpers(lambda: env_b)

    with render_context(template_name="page.html"):
        assert helpers_a["_include"]("partial.html", {}) == "from-a"
        assert helpers_b["_include"]("partial.html", {}) == "from-b"
        assert helpers_a["_include"]("partial.html", {}) == "from-a"


def test_import_cache_ignores_reused_environment_ids(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A colliding environment ``id()`` must not reuse another env's import."""
    from kida.template.render_helpers import make_render_helpers

    env_a = Environment(
        loader=DictLoader({"lib.html": "{% def greet() %}from-a{% end %}"}),
    )
    env_b = Environment(
        loader=DictLoader({"lib.html": "{% def greet() %}from-b{% end %}"}),
    )
    _force_shared_id(monkeypatch, env_a, env_b)
    helpers_a = make_render_helpers(lambda: env_a)
    helpers_b = make_render_helpers(lambda: env_b)

    with render_context(template_name="page.html"):
        imported_a = helpers_a["_import_macros"]("lib.html", False, {})
        imported_b = helpers_b["_import_macros"]("lib.html", False, {})
        imported_a_again = helpers_a["_import_macros"]("lib.html", False, {})

    with render_context(template_name="page.html"):
        assert imported_a["greet"]() == "from-a"
        assert imported_b["greet"]() == "from-b"
        assert imported_a_again["greet"]() == "from-a"
