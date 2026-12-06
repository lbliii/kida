"""Registration-time contracts for loaders, filters, and tests.

The shapes below are the ones used by chirp, chirp-ui, furatena, bengal, and
milo-cli: built-in loaders, classes with ``get_source(name)`` and
``list_templates()``, and callables whose first parameter is positional
(including ``**params``, optional arguments, ``*args``, ``str.upper``, and
``@pure`` wrappers).
"""

from __future__ import annotations

from functools import partial
from typing import Any

import pytest

from kida import (
    ChoiceLoader,
    DictLoader,
    Environment,
    Extension,
    FileSystemLoader,
    FunctionLoader,
    PrefixLoader,
    pure,
)
from kida.environment import protocols as registration_protocols
from kida.environment.filters import DEFAULT_FILTERS
from kida.environment.filters._markdown import make_markdown_filters
from kida.environment.filters._terminal import make_terminal_filters
from kida.environment.tests import DEFAULT_TESTS


def _qs(base: str, **params: object) -> str:
    """Chirp's query-string filter: one positional value, keyword arguments."""
    return base if not params else f"{base}?"


def _bem(block: str, variant: str = "", modifier: str = "", cls: str = "") -> str:
    """Chirp / chirp-ui BEM filter: one required positional, the rest optional."""
    return " ".join(part for part in (block, variant, modifier, cls) if part)


def _identity(value: object, *args: object, **kwargs: object) -> object:
    """Furatena's stub filter."""
    return value


def _dateformat(date: object, format: str = "%Y-%m-%d") -> str:
    """Bengal's date filter."""
    return f"{date}:{format}"


def _feature_enabled(feature: str) -> bool:
    """Bengal's one-argument feature filter."""
    return feature == "on"


def _validate_variant(value: str, allowed: tuple[str, ...], default: str = "") -> str:
    """chirp-ui's filter with a second required argument."""
    return value if value in allowed else default


def _rule_line(value: object = "", width: int = 78) -> str:
    """Milo's rule filter: the piped value is optional in the signature."""
    return f"{value}/{width}"


class _RecordingLoader:
    def get_source(self, name: str) -> tuple[str, str | None]:
        return f"hello {name}", None

    def list_templates(self, extensions: list[str] | None = None) -> list[str]:
        return [] if extensions is None else extensions


class _CallableFilter:
    def __call__(self, value: int, factor: int = 2) -> int:
        return value * factor


def test_protocols_are_runtime_checkable() -> None:
    loader = DictLoader({"page.html": "ok"})
    assert isinstance(loader, registration_protocols.Loader)
    assert isinstance(lambda value: value, registration_protocols.Filter)
    assert isinstance(lambda value: True, registration_protocols.Test)
    assert isinstance(str.upper, registration_protocols.Filter)
    assert not isinstance(object(), registration_protocols.Loader)
    assert not isinstance(object(), registration_protocols.Filter)


def test_builtin_loaders_filters_and_tests_match_the_contract(tmp_path: Any) -> None:
    loaders = [
        DictLoader({}),
        FileSystemLoader(tmp_path),
        FunctionLoader(lambda name: None),
        ChoiceLoader([DictLoader({})]),
        PrefixLoader({"mem": DictLoader({})}),
        _RecordingLoader(),
    ]
    for loader in loaders:
        assert isinstance(loader, registration_protocols.Loader)
        Environment(loader=loader)

    for name, func in DEFAULT_FILTERS.items():
        registration_protocols.validate_filter(name, func)
    for name, func in DEFAULT_TESTS.items():
        registration_protocols.validate_test(name, func)
    for name, func in make_terminal_filters(color=False, unicode=True).items():
        registration_protocols.validate_filter(name, func)
    for name, func in make_markdown_filters().items():
        registration_protocols.validate_filter(name, func)

    terminal = Environment(autoescape="terminal")
    for name, func in terminal.filters.items():
        registration_protocols.validate_filter(name, func)
    markdown = Environment(autoescape="markdown")
    for name, func in markdown.filters.items():
        registration_protocols.validate_filter(name, func)


def test_downstream_shaped_registrations_render() -> None:
    env = Environment(loader=DictLoader({"page.html": "{{ name | up }} {{ 2 | twice }}"}))

    @pure
    def clean(value: str) -> str:
        return value.strip()

    env.add_filter("qs", _qs)
    env.add_filter("bem", _bem)
    env.add_filter("identity", _identity)
    env.add_filter("dateformat", _dateformat)
    env.add_filter("feature_enabled", _feature_enabled)
    env.add_filter("validate_variant", _validate_variant)
    env.add_filter("rule_line", _rule_line)
    env.add_filter("up", str.upper)
    env.add_filter("as_int", int)
    env.add_filter("clean", clean)
    env.add_filter("suffix", partial(_identity, suffix="!"))
    env.add_filter("mul", _CallableFilter())
    env.add_test("deferred", lambda val: val == "deferred")
    env.update_filters({"shout": lambda value: str(value).upper()})
    env.update_tests({"positive": lambda value: value > 0})
    env.filters["twice"] = lambda value: value * 2

    assert env.filters["qs"]("/", page=2) == "/?"
    assert env.filters["bem"]("btn", variant="primary") == "btn primary"
    assert env.filters["identity"](3, 1, flag=True) == 3
    assert env.filters["suffix"]("n") == "n"
    assert env.filters["validate_variant"]("nope", ("ok",)) == ""
    assert env.from_string("{{ stamp | dateformat }}").render(stamp="today") == "today:%Y-%m-%d"
    assert env.from_string("{{ 'on' | feature_enabled }}").render() == "True"
    assert env.from_string("{{ 'x' | rule_line }}").render() == "x/78"
    assert env.from_string("{{ 'ab' | up }}").render() == "AB"
    assert env.from_string("{{ '4' | as_int }}").render() == "4"
    assert env.from_string("{{ '  hi  ' | clean }}").render() == "hi"
    assert env.from_string("{{ 3 | mul }}").render() == "6"
    assert env.from_string("{% if 'deferred' is deferred %}yes{% end %}").render() == "yes"
    assert env.from_string("{% if 1 is positive %}yes{% end %}").render() == "yes"
    assert env.get_template("page.html").render(name="ab") == "AB 4"

    @env.filter()
    def double(value: int) -> int:
        return value * 2

    @env.test("even")
    def is_even(value: int) -> bool:
        return value % 2 == 0

    assert env.from_string("{{ 4 | double }}").render() == "8"
    assert env.from_string("{% if 4 is even %}yes{% end %}").render() == "yes"


def test_bad_filter_and_test_registrations_name_the_problem() -> None:
    env = Environment()
    env.add_filter("ok", lambda value: value)

    with pytest.raises(TypeError, match="expected a callable, got int"):
        env.add_filter("double", 2)
    with pytest.raises(TypeError, match="piped value"):
        env.add_filter("now", lambda: "x")

    def keyword_only(*, value: object) -> object:
        return value

    with pytest.raises(TypeError, match="keyword_only"):
        env.add_test("ready", keyword_only)

    def keywords_only(**kwargs: object) -> object:
        return kwargs

    with pytest.raises(TypeError, match="func\\(value"):
        env.filters["kw"] = keywords_only
    with pytest.raises(TypeError, match="from _OddExtension"):
        Environment(extensions=[_OddExtension])

    assert "double" not in env.filters
    assert "now" not in env.filters
    assert "ready" not in env.tests
    assert "kw" not in env.filters
    assert env.filters["ok"]("kept") == "kept"


def test_update_is_atomic() -> None:
    env = Environment()
    env.add_filter("kept", lambda value: value)
    with pytest.raises(TypeError, match="bad"):
        env.update_filters({"also": lambda value: value, "bad": None})
    with pytest.raises(TypeError, match="bad"):
        env.filters.update({"also": lambda value: value, "bad": None})
    with pytest.raises(TypeError, match="bad"):
        env.update_tests({"also": lambda value: True, "bad": object()})
    assert "also" not in env.filters
    assert "bad" not in env.filters
    assert "also" not in env.tests
    assert env.from_string("{{ 1 | kept }}").render() == "1"


def test_loader_errors_name_the_missing_contract() -> None:
    class OnlyGet:
        def get_source(self, name: str) -> tuple[str, None]:
            return "x", None

    class NotCallable:
        get_source = "nope"

        def list_templates(self) -> list[str]:
            return []

    class JinjaStyle:
        def get_source(self, environment: object, template: str) -> tuple[str, None]:
            return template, None

        def list_templates(self) -> list[str]:
            return []

    class NeedsExtension:
        def get_source(self, name: str) -> tuple[str, None]:
            return name, None

        def list_templates(self, extensions: str) -> list[str]:
            return [extensions]

    with pytest.raises(TypeError, match="missing callable list_templates"):
        Environment(loader=OnlyGet())
    with pytest.raises(TypeError, match="not callable: get_source"):
        Environment(loader=NotCallable())
    with pytest.raises(TypeError, match="get_source\\(name\\)"):
        Environment(loader=JinjaStyle())
    with pytest.raises(TypeError, match="list_templates\\(\\)"):
        Environment(loader=NeedsExtension())
    with pytest.raises(TypeError, match="pass an instance"):
        Environment(loader=DictLoader)

    env = Environment(loader=DictLoader({"a.html": "A"}))
    with pytest.raises(TypeError, match="object"):
        env.loader = object()
    assert env.get_template("a.html").render() == "A"
    env.loader = None
    env.loader = _RecordingLoader()
    assert env.get_template("page").render() == "hello page"


def test_function_loader_checks_the_wrapped_callable() -> None:
    assert FunctionLoader(lambda name: "ok").get_source("page") == ("ok", "<function>")
    with pytest.raises(TypeError, match="Got NoneType"):
        FunctionLoader(None)
    with pytest.raises(TypeError, match="load_func\\(name\\)"):
        FunctionLoader(lambda: None)


def test_uninspectable_callable_is_accepted() -> None:
    class Weird:
        def __call__(self, *args: object, **kwargs: object) -> object:
            return args[0]

        __signature__ = "nope"

    env = Environment()
    env.add_filter("w", Weird())
    assert env.from_string("{{ 7 | w }}").render() == "7"


class _OddExtension(Extension):
    def get_filters(self) -> dict[str, Any]:
        return {"nope": None}

    def get_tests(self) -> dict[str, Any]:
        return {}
