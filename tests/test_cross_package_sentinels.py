"""Public homes for the cross-package sentinels keep the old objects."""

from __future__ import annotations

import pytest

from kida import Environment, SandboxedEnvironment
from kida.environment.core import _identity_gettext, identity_gettext
from kida.environment.filters._terminal import _get_box
from kida.render_context import (
    _coverage_data,
    get_coverage_data,
    reset_coverage_data,
    set_coverage_data,
)
from kida.template.helpers import (
    _MISS,
    MISSING,
    UNDEFINED,
    Undefined,
    _Undefined,
    safe_getattr,
)
from kida.template.helpers import spaceless as template_spaceless
from kida.utils.html import _SPACELESS_RE
from kida.utils.html import spaceless as html_spaceless
from kida.utils.terminal_boxes import _STYLES, STYLES, BoxSet


def test_undefined_alias_preserves_class_identity() -> None:
    assert Undefined is _Undefined
    assert Undefined.__name__ == "_Undefined"
    assert isinstance(UNDEFINED, Undefined)
    assert Undefined() == UNDEFINED
    assert repr(UNDEFINED) == "Undefined"


def test_missing_sentinel_is_shared_with_sandbox_lookups() -> None:
    assert MISSING is _MISS
    assert MISSING is not UNDEFINED

    class Carrier:
        marker = MISSING

    assert safe_getattr(Carrier(), "marker") is UNDEFINED
    assert safe_getattr({"marker": MISSING}, "marker") is UNDEFINED

    env = SandboxedEnvironment(strict_undefined=False)
    rendered = env.from_string("{{ box.marker }}|{{ data.kept }}|{{ data.marker }}").render(
        box=Carrier(),
        data={"kept": "yes", "marker": MISSING},
    )
    assert rendered == "|yes|"


def test_coverage_accessors_use_the_private_contextvar() -> None:
    assert _coverage_data.name == "_coverage_data"
    previous = _coverage_data.set(None)
    try:
        outer = {"a.html": {1}}
        inner = {"b.html": {2}}
        outer_token = set_coverage_data(outer)
        inner_token = set_coverage_data(inner)
        assert get_coverage_data() is inner
        assert _coverage_data.get(None) is inner
        reset_coverage_data(inner_token)
        assert get_coverage_data() is outer
        reset_coverage_data(outer_token)
        assert get_coverage_data() is None
    finally:
        _coverage_data.reset(previous)


def test_styles_view_reads_the_private_table() -> None:
    assert set(STYLES) == set(_STYLES)
    for name in _STYLES:
        assert STYLES[name] is _STYLES[name]
    with pytest.raises(TypeError):
        STYLES["ascii"] = _STYLES["light"]
    assert _get_box("round", True) is STYLES["round"]
    assert _get_box("missing", True) is STYLES["light"]
    assert _get_box("round", False) is STYLES["ascii"]
    assert BoxSet().round is STYLES["round"]
    assert BoxSet(unicode=False).round is STYLES["ascii"]


def test_template_spaceless_delegates_to_html_spaceless() -> None:
    sample = "<ul>\n  <li>a</li>\n</ul>"
    assert template_spaceless(sample) == html_spaceless(sample)
    assert template_spaceless(sample) == _SPACELESS_RE.sub("><", sample).strip()
    rendered = (
        Environment().from_string("{% spaceless %}<ul>\n  <li>a</li>\n</ul>{% end %}").render()
    )
    assert rendered == "<ul><li>a</li></ul>"


def test_identity_gettext_alias_preserves_function_identity() -> None:
    assert identity_gettext is _identity_gettext
    assert identity_gettext.__name__ == "_identity_gettext"
    assert identity_gettext("Hello") == "Hello"
    env = Environment()
    assert env._gettext is identity_gettext
    assert env.globals["_"] is identity_gettext
