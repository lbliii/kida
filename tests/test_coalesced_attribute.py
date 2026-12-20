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
