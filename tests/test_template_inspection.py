"""Read-only Template inspection properties preserve render output."""

from __future__ import annotations

import pytest

from kida import Environment, Markup
from kida.exceptions import TemplateRuntimeError


def test_inspection_properties_match_retained_fields() -> None:
    env = Environment()
    template = env.from_string("Hello {{ name }}", name="hello.html")

    assert template.render(name="<b>") == "Hello &lt;b&gt;"
    assert template.render(name=Markup("<b>ok</b>")) == "Hello <b>ok</b>"
    assert template.source == "Hello {{ name }}"
    assert template.name == "hello.html"
    assert template.filename is template._filename
    assert template.optimized_ast is template._optimized_ast
    assert template.optimized_ast is not None
    assert template.environment is env

    bare = Environment(preserve_ast=False).from_string("Hi")
    assert bare.source == "Hi"
    assert bare.optimized_ast is None
    assert bare.render() == "Hi"


def test_collected_environment_is_none() -> None:
    template = Environment().from_string("Hi")
    template._env_ref = lambda: None

    assert template.environment is None
    with pytest.raises(TemplateRuntimeError):
        _ = template._env
