"""A missing final attribute in ?? is a fallback, not an author error."""

import pytest

from kida import Environment, Markup, SandboxedEnvironment
from kida.exceptions import UndefinedError
from kida.sandbox import SecurityError


def test_nav_leaf_skips_discarded_diagnostic(monkeypatch):
    import kida.template.helpers as helpers

    calls = []
    original = helpers._raise_undefined_attr

    def record(obj, name, **kwargs):
        calls.append(name)
        return original(obj, name, **kwargs)

    monkeypatch.setattr(helpers, "_raise_undefined_attr", record)
    env = Environment()
    page = env.from_string(
        "{% block nav %}{% for item in nav %}{{ item.children ?? '<leaf>' }}{% end %}{% end %}"
    )
    nav = [{"title": "Docs"}, {"children": Markup("<b>nested</b>")}]
    expected = "&lt;leaf&gt;<b>nested</b>"
    assert page.render(nav=nav) == expected
    assert page.render_block("nav", nav=nav) == expected
    assert "".join(page.render_stream(nav=nav)) == expected
    assert calls == []

    with pytest.raises(UndefinedError, match="children"):
        env.from_string("{{ item.children }}").render(item={"child": 1})
    assert calls == ["children"]


@pytest.mark.parametrize("strict", [True, False])
def test_coalesced_lookup_keeps_dot_semantics_and_lazy_fallback(strict):
    env = Environment(strict_undefined=strict)
    template = env.from_string("{{ item.items ?? fallback() }}")
    calls = []

    def fallback():
        calls.append(1)
        return "default"

    for value, expected in [(None, ""), (False, "False"), (0, "0"), ("<x>", "&lt;x&gt;")]:
        assert template.render(item={"items": value}, fallback=fallback) == expected
    assert not calls
    assert template.render(item=None, fallback=fallback) == "default"
    assert calls == [1]
    assert env.from_string("{{ missing.item ?? 'ok' }}").render() == "ok"


def test_coalesced_lookup_keeps_sandbox_policy():
    env = SandboxedEnvironment()
    with pytest.raises(SecurityError):
        env.from_string("{{ item.__class__ ?? 'fallback' }}").render(item={})


def test_optional_names_do_not_build_discarded_diagnostics(monkeypatch):
    seen = []
    original = UndefinedError._closest_available_name

    def record(error):
        seen.append(error.name)
        return original(error)

    monkeypatch.setattr(UndefinedError, "_closest_available_name", record)
    env = Environment()
    page = env.from_string(
        "{% block body %}{{ error_title is defined }}:{{ landing | default('no') }}:"
        "{{ show_search ?? false }}{% end %}"
    )
    assert page.render() == page.render_block("body") == "False:no:False"
    assert seen == []
    with pytest.raises(UndefinedError) as exc:
        env.from_string("{{ landng }}").render(landing=True)
    assert seen == ["landng"]
    assert exc.value.suggestion == "landing"


def test_optional_names_preserve_scope_and_default_argument_order():
    env = Environment()
    page = env.from_string(
        "{% if true %}{% set value = false %}{{ value ?? 'no' }}:"
        "{{ value | default('yes', true) }}:{{ value is defined }}{% end %}"
        ":{{ value | d('outer') }}:{{ missing is undefined }}"
    )
    assert page.render() == "False:yes:True:outer:True"

    class Flag:
        def __bool__(self):
            pytest.fail("A missing value returns before testing the boolean flag")

    assert env.from_string("{{ missing | default('ok', flag) }}").render(flag=Flag()) == "ok"
    with pytest.raises(UndefinedError, match="fallback"):
        env.from_string("{{ present | default(fallback) }}").render(present=True)
    with pytest.raises(UndefinedError, match="other"):
        env.from_string("{{ missing ?? other }}").render()


def test_local_attribute_literal_fallback_avoids_deferred_calls(monkeypatch):
    import kida.template.core as core

    def unexpected_call(*args):
        pytest.fail("A local attribute and a constant fallback need no deferred calls")

    monkeypatch.setattr(core, "null_coalesce", unexpected_call)
    env = Environment()
    page = env.from_string(
        "{% def node(item) %}{{ item.title ?? '<none>' }}{% end %}"
        "{% for item in items %}{{ node(item) }}:{{ item.active ?? false }};{% end %}"
    )
    items = [{"title": None}, {"active": 0}, {"title": Markup("<b>ok</b>"), "active": True}]
    expected = ":False;&lt;none&gt;:0;<b>ok</b>:True;"
    assert page.render(items=items) == expected
    assert "".join(page.render_stream(items=items)) == expected


def test_literal_fallback_honors_active_getter_and_errors():
    env = SandboxedEnvironment()
    with pytest.raises(SecurityError):
        env.from_string("{% for x in xs %}{{ x.__class__ ?? 'ok' }}{% end %}").render(xs=[{}])

    class Entry:
        @property
        def title(self):
            raise UndefinedError("title")

    env = Environment()
    page = env.from_string("{% for item in items %}{{ item.title ?? 'ok' }}{% end %}")
    assert page.render(items=[Entry()]) == "ok"


def test_compound_guard_short_circuits_and_dynamic_fallback_stays_lazy():
    env = Environment()

    def unexpected():
        pytest.fail("unreachable expression ran")

    page = env.from_string(
        "{{ absent.field(unexpected()) | default('ok') }}"
        "{% for x in xs %}{{ x.value ?? unexpected() }}{% end %}"
    )
    assert page.render(xs=[{"value": 0}], unexpected=unexpected) == "ok0"
