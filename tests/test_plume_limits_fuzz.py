"""Fuzz the error-handling and state-reset gaps the Plume stress pages found in Kida.

Plume hands Kida a self-contained layout compiled in a SandboxedEnvironment
(autoescape, validate_calls, strict_undefined). These properties pin what that
combination must do, and what it does not do yet:

* errors point at the line the construct is written on, and carry no terminal color codes
  unless color is wanted
* a call with missing arguments, a typo'd field, a wrongly shaped row: loud, not empty
* a top-level let survives render, render_block and render_with_blocks
* escaping in script, attribute and URL contexts
* CSS with braces and at-rules written at column zero passes through the lexer intact

Plain tests guard behavior that works. `finding(...)` marks behavior that should work and
does not: a strict xfail that reports XPASS when the gap closes, so the marker comes off in
the same change. Modes: tests/fuzz_budget.py (KIDA_FUZZ=ci|random).
"""

from __future__ import annotations

import json
import re
import sys
from urllib.parse import parse_qs

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from kida import TemplateError, TemplateRuntimeError, TemplateSyntaxError, UndefinedError
from kida.environment import terminal
from kida.sandbox import SecurityError
from tests.fuzz_budget import fuzz_settings
from tests.test_plume_style_fuzz import compile_quiet, plume_env

_FUZZ = fuzz_settings(120)
ANSI = re.compile(r"\x1b\[[0-9;]*m")
ESC = "\x1b"
_GAP = (AssertionError, pytest.fail.Exception)


def finding(reason: str):
    """Strict xfail for behavior Kida should have: XPASS means the gap closed, so remove the marker."""
    return pytest.mark.xfail(strict=True, raises=_GAP, reason="finding: " + reason)


def plain(e: BaseException) -> str:
    return ANSI.sub("", str(e))


def _lines(before: int, marker: str, after: int) -> tuple[str, int]:
    """A template with marker on a known line; returns (source, that 1-based line)."""
    head = [f"<p>filler {i}</p>" for i in range(before)]
    tail = [f"<p>tail {i}</p>" for i in range(after)]
    return "\n".join([*head, marker, *tail]), before + 1


# --- locations ----------------------------------------------------------------------------------


@_FUZZ
@given(
    before=st.integers(0, 8),
    after=st.integers(0, 4),
    name=st.from_regex(r"nope[a-z]{0,5}", fullmatch=True),
)
def test_an_undefined_name_is_reported_on_its_own_line(before, after, name) -> None:
    source, line = _lines(before, f"<p>{{{{ {name} }}}}</p>", after)
    with pytest.raises(UndefinedError) as info:
        compile_quiet(plume_env(), source).render()
    assert info.value.lineno == line
    assert f"page.html:{line}" in plain(info.value) and name in plain(info.value)


@_FUZZ
@given(
    before=st.integers(0, 8),
    after=st.integers(0, 4),
    bad=st.sampled_from(["{{ 1 + }}", "{{ x | }}", "{% for %}", "{{ (1 }}"]),
)
def test_a_syntax_error_is_reported_on_its_own_line(before, after, bad) -> None:
    source, line = _lines(before, bad, after)
    with pytest.raises(TemplateSyntaxError) as info:
        compile_quiet(plume_env(), source)
    assert info.value.lineno == line, (bad, info.value.lineno, line)


@_FUZZ
@given(before=st.integers(0, 6), after=st.integers(0, 3), given_args=st.integers(0, 2))
def test_a_call_missing_arguments_is_reported_on_the_call_line(before, after, given_args) -> None:
    call = "badge(" + ", ".join(["1", "'x'", "True"][:given_args]) + ")"
    head = "{% def badge(n: int, label: str, on: bool) %}<b>{{ n }}{{ label }}</b>{% end %}"
    body, line = _lines(before, f"<p>{{{{ {call} }}}}</p>", after)
    template = compile_quiet(plume_env(), head + "\n" + body)
    with pytest.raises(TemplateRuntimeError) as info:
        template.render()
    assert info.value.lineno == line + 1, (info.value.lineno, line + 1)
    assert "missing" in plain(info.value)


@_FUZZ
@given(before=st.integers(0, 4), bad=st.sampled_from(["{{ 1 + }}", "{{ (1 }}"]))
def test_a_syntax_error_names_the_template(before, bad) -> None:
    source, _ = _lines(before, bad, 0)
    with pytest.raises(TemplateSyntaxError) as info:
        compile_quiet(plume_env(), source, name="layout.html")
    assert "layout.html" in str(info.value)


# --- raw color codes ----------------------------------------------------------------------------


@pytest.fixture
def colored_output(monkeypatch):
    """Exercise colored *output* with captured diagnostics even on a headless CI runner."""
    monkeypatch.setattr(terminal, "_USE_COLORS", True)
    monkeypatch.setattr(sys.stderr, "isatty", lambda: False)
    monkeypatch.delenv("NO_COLOR", raising=False)


@pytest.mark.usefixtures("colored_output")
@_FUZZ
@given(before=st.integers(0, 3), name=st.from_regex(r"nope[a-z]{0,3}", fullmatch=True))
def test_a_render_error_message_is_plain_text_when_output_is_not_a_terminal(before, name) -> None:
    source, _ = _lines(before, f"{{{{ {name} }}}}", 0)
    with pytest.raises(TemplateError) as info:
        compile_quiet(plume_env(), source).render()
    assert ESC not in str(info.value)


def test_no_color_is_honored(colored_output, monkeypatch) -> None:
    monkeypatch.setattr(sys.stderr, "isatty", lambda: True)
    monkeypatch.setenv("NO_COLOR", "1")
    with pytest.raises(TemplateError) as info:
        compile_quiet(plume_env(), "{{ nope }}").render()
    assert ESC not in str(info.value)


@_FUZZ
@given(st.sampled_from(["{{ 1 + }}", "{% for %}", "{{ (1 }}", "{% if x %}", "{{ x | }}"]))
def test_compile_errors_are_plain_text(bad) -> None:
    """Both syntax errors and render-time diagnostics stay plain in captured output."""
    with pytest.raises(TemplateError) as info:
        compile_quiet(plume_env(), bad)
    assert ESC not in str(info.value)


# --- silent wrong output ------------------------------------------------------------------------

_TYPO_SHAPES = [
    "{% for t in tasks %}{{ t.@ }}{% end %}",
    "{{ tasks[0].@ }}",
    "{% for g in groups %}{% for t in g.rows %}{{ t.@ }}{% end %}{% end %}",
    "{% for i in range(2) %}{{ tasks[i].@ }}{% end %}",
]
_CTX = {"tasks": [{"title": "a"}, {"title": "b"}], "groups": [{"rows": [{"title": "c"}]}]}
# Dotted lookup falls back to real dictionary methods. The sandbox also
# reserves mutating collection names when there is no stored value.
_MUTATORS = {
    "append",
    "extend",
    "insert",
    "pop",
    "remove",
    "sort",
    "reverse",
    "clear",
    "update",
    "add",
    "discard",
}
_FIELD = st.from_regex(r"[a-z]{3,7}", fullmatch=True).filter(
    lambda name: name != "title" and not hasattr(dict, name) and name not in _MUTATORS
)


@pytest.mark.parametrize("shape", _TYPO_SHAPES)
def test_pop_field_takes_precedence_over_a_dictionary_method(shape: str) -> None:
    from kida import Environment

    source = shape.replace("@", "pop")
    row = {"pop": "stored"}
    context = {"tasks": [row, row], "groups": [{"rows": [row]}]}
    plain_template = Environment(strict_undefined=True).from_string(source)
    sandbox_template = compile_quiet(plume_env(), source)
    assert "pop" in plain_template.render(**_CTX)
    with pytest.raises(SecurityError, match="pop"):
        sandbox_template.render(**_CTX)
    for template in (plain_template, sandbox_template):
        assert template.render(**context) in {"stored", "storedstored"}


@_FUZZ
@given(shape=st.sampled_from(_TYPO_SHAPES), typo=_FIELD)
def test_the_plain_environment_names_a_misspelled_field_in_every_shape(shape, typo) -> None:
    """Control: Environment(strict_undefined=True) already fails loudly for each shape."""
    from kida import Environment

    template = compile_quiet(
        Environment(autoescape=True, strict_undefined=True), shape.replace("@", typo)
    )  # type: ignore[arg-type]
    with pytest.raises(UndefinedError, match=typo):
        template.render(**_CTX)


@_FUZZ
@given(shape=st.sampled_from(_TYPO_SHAPES), typo=_FIELD)
def test_the_sandbox_names_a_misspelled_field_in_every_shape(shape, typo) -> None:
    template = compile_quiet(plume_env(), shape.replace("@", typo))
    with pytest.raises(UndefinedError, match=typo):
        template.render(**_CTX)


@_FUZZ
@given(shape=st.sampled_from(_TYPO_SHAPES))
def test_the_right_field_renders_in_every_shape(shape) -> None:
    out = compile_quiet(plume_env(), shape.replace("@", "title")).render(**_CTX)
    assert out and any(v in out for v in "abc")


@_FUZZ
@given(
    rows=st.lists(
        st.one_of(st.integers(), st.text("ab", max_size=3), st.none()), min_size=1, max_size=4
    )
)
def test_rows_of_the_wrong_type_fail_loudly(rows) -> None:
    template = compile_quiet(plume_env(), "{% for r in rows %}[{{ r.label }}]{% end %}")
    with pytest.raises(TemplateError):
        template.render(rows=rows)


@finding("a component argument of the wrong type is not checked: badge('x', 3) renders 'x:3'")
@_FUZZ
@given(
    call=st.sampled_from(
        ["badge('x', 3)", "badge('x', 'y')", "badge(None, 'y')", "badge(1.5, 'y')"]
    )
)
def test_a_wrongly_typed_component_argument_fails(call) -> None:
    template = compile_quiet(
        plume_env(),
        "{% def badge(n: int, label: str) %}{{ n }}:{{ label }}{% end %}{{ " + call + " }}",
    )
    with pytest.raises(TemplateError):
        template.render()


@_FUZZ
@given(extra=st.sampled_from(["bogus=1", "n=2", "nope='x'"]))
def test_an_unknown_or_repeated_keyword_argument_is_loud(extra) -> None:
    template = compile_quiet(
        plume_env(), "{% def badge(n: int) %}{{ n }}{% end %}{{ badge(1, " + extra + ") }}"
    )
    with pytest.raises(TemplateError):
        template.render()


@_FUZZ
@given(arity=st.integers(1, 4), omit=st.integers(0, 3))
def test_a_call_missing_arguments_warns_at_compile_time_and_raises_at_render(arity, omit) -> None:
    omit = omit % arity
    params = [f"p{i}: int" for i in range(arity)]
    args = ", ".join(str(i) for i in range(arity) if i != omit)
    source = "{% def f(" + ", ".join(params) + ") %}x{% end %}{{ f(" + args + ") }}"
    template = compile_quiet(plume_env(), source)
    assert any("missing" in w.message for w in template.warnings), [
        w.message for w in template.warnings
    ]
    with pytest.raises(TemplateRuntimeError, match=f"p{omit}"):
        template.render()


# --- top-level let ------------------------------------------------------------------------------

_LETS = [
    "{% let n = xs | length %}",
    "{% let n = xs | length %}{% let m = n + 1 %}",
    "{% let first = xs | first %}{% let n = first | string | upper %}",
    "{% let n = 'x' %}{% let n = n ~ 'y' %}",
]
_BLOCKS = "{% block a %}<ul>{% for x in xs %}<li>{{ x }}</li>{% end %}</ul>{% end %}<i>{{ n }}</i>{% block b %}<u>{{ n }}</u>{% end %}"


@_FUZZ
@given(
    lets=st.sampled_from(_LETS),
    where=st.sampled_from(["top", "between", "inside-wrapper"]),
    xs=st.lists(st.integers(0, 9), min_size=1, max_size=4),
)
def test_a_top_level_let_agrees_across_render_render_block_and_render_with_blocks(
    lets, where, xs
) -> None:
    source = {
        "top": lets + _BLOCKS,
        "between": "<header>h</header>" + lets + "<main>" + _BLOCKS + "</main>",
        "inside-wrapper": "<main>" + lets + _BLOCKS + "</main>",
    }[where]
    template = compile_quiet(plume_env(), source)
    whole = template.render(xs=xs)
    assert template.render_block("a", xs=xs) in whole
    assert template.render_with_blocks({}, xs=xs) == whole
    swapped = template.render_with_blocks({"b": "<SWAP/>"}, xs=xs)
    assert "<SWAP/>" in swapped and swapped.replace("<SWAP/>", "") == whole.replace(
        template.render_block("b", xs=xs), ""
    )


# --- escaping in script, attribute and URL contexts -----------------------------------------------

_NASTY = st.lists(
    st.sampled_from(
        [
            *"ab \"'\\/<>&\u2028\u2029\u00e9\n",
            "</script>",
            "<!--",
            "-->",
            "\\u0022",
            "{{",
            "%}",
        ]
    ),
    max_size=8,
).map("".join)


@_FUZZ
@given(_NASTY)
def test_tojson_in_a_script_round_trips_and_cannot_close_the_script(value) -> None:
    out = compile_quiet(plume_env(), '<script id="d">var v = {{ v | tojson }};</script>').render(
        v=value
    )
    assert out.count("</script>") == 1 and "<!--" not in out
    m = re.search(r"var v = (.*?);</script>", out, re.DOTALL)
    assert m and json.loads(m.group(1)) == value


@_FUZZ
@given(
    value=_NASTY,
    nested=st.recursive(
        st.one_of(st.none(), st.booleans(), st.integers(), st.text("a<>&'\"", max_size=4)),
        lambda s: st.one_of(
            st.lists(s, max_size=3),
            st.dictionaries(st.text("ab", min_size=1, max_size=2), s, max_size=2),
        ),
        max_leaves=6,
    ),
)
def test_tojson_round_trips_structures(value, nested) -> None:
    out = compile_quiet(plume_env(), "<script>var v = {{ v | tojson }};</script>").render(
        v={"s": value, "n": nested}
    )
    m = re.search(r"var v = (.*?);</script>", out, re.DOTALL)
    assert m and json.loads(m.group(1)) == {"s": value, "n": nested} and out.count("</script>") == 1


@_FUZZ
@given(_NASTY)
def test_a_value_cannot_break_out_of_text_or_a_quoted_attribute(value) -> None:
    out = compile_quiet(plume_env(), "<p title=\"{{ v }}\" data-x='{{ v }}'>{{ v }}</p>").render(
        v=value
    )
    m = re.fullmatch(r"<p title=\"([^\"]*)\" data-x='([^']*)'>(.*)</p>", out, re.DOTALL)
    assert m, out
    for part in m.groups():
        assert not set(part) & set("<>\"'") and not re.search(
            r"&(?!(amp|lt|gt|quot|#39|#x27|#34);)", part
        ), part


@_FUZZ
@given(_NASTY)
def test_a_value_in_a_script_string_cannot_close_the_script_or_the_string(value) -> None:
    """HTML escaping makes the literal safe to parse, not correct: the value arrives HTML-escaped (use tojson)."""
    out = compile_quiet(plume_env(), "<script>var q = '{{ v }}';</script>").render(v=value)
    assert out.count("</script>") == 1
    inner = out[len("<script>var q = '") : -len("';</script>")]
    assert not set(inner) & set("<>'\"")


@_FUZZ
@given(st.text(alphabet=st.characters(blacklist_categories=("Cs", "Cc")), max_size=12))
def test_urlencode_round_trips_through_a_query_string(value) -> None:
    out = compile_quiet(plume_env(), '<a href="/s?q={{ v | urlencode }}">x</a>').render(v=value)
    m = re.fullmatch(r'<a href="/s\?q=([^"]*)">x</a>', out)
    assert m, out
    assert (
        parse_qs("q=" + m.group(1).replace("&amp;", "&"), keep_blank_values=True).get("q", [""])[0]
        == value
    )


# --- CSS and column-zero @ lines -----------------------------------------------------------------

AT_RULES = [
    "media",
    "supports",
    "keyframes",
    "font-face",
    "layer",
    "container",
    "property",
    "counter-style",
    "view-transition",
    "font-palette-values",
    "position-try",
    "font-feature-values",
    "starting-style",
    "scope",
    "page",
]
_SEL = st.sampled_from([".a", "a", "*", "x y", ":root", "[data-x]"])
_DECL = st.sampled_from(
    ["color:red", "color: red;", "margin:0 auto", "content:'}'", "background:url(a.png)"]
)


@st.composite
def css_rule(draw: st.DrawFn) -> str:
    """CSS that never contains a Kida delimiter: at-rules at column 0, nesting, minified or spaced."""
    sp = draw(st.sampled_from(["", " "]))
    inner = f"{draw(_SEL)}{sp}{{{sp}{draw(_DECL)}{sp}}}"
    rule = draw(st.sampled_from(AT_RULES))
    return (
        f"@{rule} x{sp}{{{sp}{inner}{sp}}}"
        if draw(st.booleans())
        else f"@{rule} x{sp}{{{sp}{draw(_DECL)}{sp}}}"
    )


@_FUZZ
@given(rules=st.lists(css_rule(), min_size=1, max_size=4))
def test_css_at_rules_at_column_zero_pass_through_verbatim(rules) -> None:
    css = "\n".join(rules)
    assume(not re.search(r"\{[{%#]", css))
    source = "<style>\n" + css + "\n</style>\n<p>{{ x }}</p>"
    out = compile_quiet(plume_env(), source).render(x="ok")
    assert out == source.replace("{{ x }}", "ok")


@finding(
    "{# inside minified CSS starts a Kida comment that runs to the next #}: the CSS and the markup after it vanish with no error"
)
@_FUZZ
@given(sel=st.sampled_from(["#id", "#a", "#main"]), rule=st.sampled_from(AT_RULES[:6]))
def test_minified_css_with_an_id_after_a_brace_does_not_swallow_later_markup(sel, rule) -> None:
    source = f"<style>@{rule} x{{{sel}{{color:red}}}}</style><p>keep</p>{{# a note #}}<p>tail</p>"
    out = compile_quiet(plume_env(), source).render()
    assert "<p>keep</p>" in out and f"{sel}{{color:red}}" in out


@_FUZZ
@given(sel=st.sampled_from(["#id", "#a", "#main"]), rule=st.sampled_from(AT_RULES[:6]))
def test_a_space_after_the_brace_keeps_the_css(sel, rule) -> None:
    """The documented workaround: write { #id so the lexer does not see a comment."""
    source = f"<style>@{rule} x{{ {sel}{{color:red}}}}</style><p>keep</p>{{# a note #}}<p>tail</p>"
    out = compile_quiet(plume_env(), source).render()
    assert "<p>keep</p>" in out and "<p>tail</p>" in out and f"{sel}{{color:red}}" in out
