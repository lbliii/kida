"""Differential render-correctness corpus: Kida versus Jinja2 on shared syntax.

Every case renders with both engines using the same templates, the same context
and autoescaping on. See docs/jinja-differential-corpus.md for how to read and
extend it.

- A case not listed below must render identically, or the test fails.
- KNOWN_DIFFERENCES are intentional Kida semantics. Their test asserts the two
  engines still differ, so an entry that stops differing must be removed.
- SUSPECTED_BUGS are divergences that look like Kida defects. They are strict
  xfails: when a fix lands, the case starts passing and the entry must move
  out of this list. They are not resolved by loosening Kida to match Jinja.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import pytest

from kida import DictLoader, Environment

jinja2 = pytest.importorskip("jinja2")


@dataclass(frozen=True, slots=True)
class Case:
    id: str
    template: str
    context: dict[str, Any] = field(default_factory=dict)
    templates: dict[str, str] = field(default_factory=dict)


class _Obj:
    name = "z"


class _Flag:
    def __init__(self, on: bool, n: str) -> None:
        self.on = on
        self.n = n


CASES: tuple[Case, ...] = (
    Case("text_only", "Hello, world!"),
    Case("var", "Hello {{ name }}!", context={"name": "Kida"}),
    Case("var_attr", "{{ user.name }}", context={"user": {"name": "Ada"}}),
    Case("var_subscript", "{{ items[1] }}", context={"items": [1, 2, 3]}),
    Case("dict_key", "{{ d['a'] }}", context={"d": {"a": 7}}),
    Case("autoescape", "{{ html }}", context={"html": "<b>&\"'</b>"}),
    Case("safe_filter", "{{ html | safe }}", context={"html": "<b>x</b>"}),
    Case("escape_filter", "{{ s | e }}", context={"s": "<a>"}),
    Case("int_math", "{{ 1 + 2 * 3 }}"),
    Case("float_div", "{{ 7 / 2 }}"),
    Case("floor_div", "{{ 7 // 2 }}"),
    Case("modulo", "{{ 7 % 3 }}"),
    Case("power", "{{ 2 ** 10 }}"),
    Case("string_concat", "{{ 'a' ~ 1 ~ 'b' }}"),
    Case("compare_chain", "{{ 1 < 2 < 3 }}"),
    Case("and_or_not", "{{ true and not false or false }}"),
    Case("in_operator", "{{ 2 in [1, 2] }}"),
    Case("not_in", "{{ 5 not in [1, 2] }}"),
    Case("ternary", "{{ 'yes' if flag else 'no' }}", context={"flag": True}),
    Case("ternary_no_else", "[{{ 'yes' if flag }}]", context={"flag": False}),
    Case("list_literal", "{{ [1, 2, 3] | join(',') }}"),
    Case("tuple_literal", "{{ (1, 2) | join('-') }}"),
    Case("dict_literal", "{{ {'a': 1}['a'] }}"),
    Case("none_literal", "{{ none }}"),
    Case("bool_literal", "{{ true }} {{ false }}"),
    Case(
        "if_else",
        "{% if n > 1 %}many{% elif n == 1 %}one{% else %}none{% endif %}",
        context={"n": 1},
    ),
    Case("for_loop", "{% for x in xs %}{{ x }},{% endfor %}", context={"xs": [1, 2, 3]}),
    Case("for_else", "{% for x in xs %}{{ x }}{% else %}empty{% endfor %}", context={"xs": []}),
    Case(
        "loop_index",
        "{% for x in xs %}{{ loop.index }}/{{ loop.length }} {% endfor %}",
        context={"xs": "abc"},
    ),
    Case("loop_index0", "{% for x in xs %}{{ loop.index0 }}{% endfor %}", context={"xs": "abc"}),
    Case(
        "loop_first_last",
        "{% for x in xs %}{% if loop.first %}[{% endif %}{{ x }}{% if loop.last %}]{% endif %}{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case(
        "loop_revindex",
        "{% for x in xs %}{{ loop.revindex }}{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case(
        "for_unpack",
        "{% for k, v in pairs %}{{ k }}={{ v }};{% endfor %}",
        context={"pairs": [("a", 1), ("b", 2)]},
    ),
    Case(
        "for_dict_items",
        "{% for k, v in d.items() %}{{ k }}{{ v }}{% endfor %}",
        context={"d": {"x": 1, "y": 2}},
    ),
    Case(
        "nested_for",
        "{% for r in rows %}{% for c in r %}{{ c }}{% endfor %}|{% endfor %}",
        context={"rows": [[1, 2], [3]]},
    ),
    Case(
        "for_filter_cond",
        "{% for x in xs if x > 1 %}{{ x }}{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case("set_toplevel", "{% set x = 5 %}{{ x }}"),
    Case(
        "set_in_for_scoped", "{% set x = 0 %}{% for i in [1,2] %}{% set x = i %}{% endfor %}{{ x }}"
    ),
    Case("set_block_capture", "{% set x %}captured{% endset %}{{ x }}"),
    Case("with_block", "{% with a = 1 %}{{ a }}{% endwith %}"),
    Case("comment", "a{# hidden #}b"),
    Case("raw_block", "{% raw %}{{ not rendered }}{% endraw %}"),
    Case("whitespace_trim", "a  {{- 'b' -}}  c"),
    Case("whitespace_block_trim", "a\n{%- if true -%}\n b \n{%- endif -%}\nc"),
    Case("filter_upper", "{{ s | upper }}", context={"s": "abc"}),
    Case("filter_lower", "{{ s | lower }}", context={"s": "ABC"}),
    Case("filter_title", "{{ s | title }}", context={"s": "hello world"}),
    Case("filter_capitalize", "{{ s | capitalize }}", context={"s": "hELLO"}),
    Case("filter_trim", "[{{ s | trim }}]", context={"s": "  x  "}),
    Case("filter_default", "{{ missing | default('fallback') }}"),
    Case("filter_default_falsy", "{{ '' | default('fb', true) }}"),
    Case("filter_length", "{{ xs | length }}", context={"xs": [1, 2, 3]}),
    Case("filter_first_last", "{{ xs | first }}{{ xs | last }}", context={"xs": [1, 2, 3]}),
    Case("filter_join", "{{ xs | join(', ') }}", context={"xs": ["a", "b"]}),
    Case(
        "filter_join_attr",
        "{{ users | join(', ', attribute='n') }}",
        context={"users": [{"n": "a"}, {"n": "b"}]},
    ),
    Case("filter_replace", "{{ s | replace('a', 'o') }}", context={"s": "banana"}),
    Case("filter_reverse", "{{ s | reverse }}", context={"s": "abc"}),
    Case("filter_sort", "{{ xs | sort | join }}", context={"xs": [3, 1, 2]}),
    Case(
        "filter_sort_attr",
        "{{ xs | sort(attribute='k') | map(attribute='k') | join }}",
        context={"xs": [{"k": 2}, {"k": 1}]},
    ),
    Case(
        "filter_map_attr",
        "{{ xs | map(attribute='a') | join(',') }}",
        context={"xs": [{"a": 1}, {"a": 2}]},
    ),
    Case("filter_select", "{{ xs | select('odd') | join }}", context={"xs": [1, 2, 3]}),
    Case("filter_reject", "{{ xs | reject('odd') | join }}", context={"xs": [1, 2, 3]}),
    Case(
        "filter_selectattr",
        "{{ xs | selectattr('on') | map(attribute='n') | join }}",
        context={"xs": [{"on": True, "n": "a"}, {"on": False, "n": "b"}]},
    ),
    Case(
        "filter_rejectattr_lt",
        "{{ xs | rejectattr('age', 'lt', 18) | map(attribute='n') | join }}",
        context={"xs": [{"n": "a", "age": 10}, {"n": "b", "age": 20}, {"n": "c", "age": 18}]},
    ),
    Case(
        "filter_selectattr_gt",
        "{{ xs | selectattr('age', 'gt', 10) | map(attribute='n') | join }}",
        context={"xs": [{"n": "a", "age": 10}, {"n": "b", "age": 20}, {"n": "c", "age": 18}]},
    ),
    Case("filter_select_lt", "{{ xs | select('lt', 3) | join }}", context={"xs": [1, 2, 3, 4]}),
    Case("filter_sum", "{{ xs | sum }}", context={"xs": [1, 2, 3]}),
    Case(
        "filter_sum_attr_dict",
        "{{ xs | sum(attribute='n') }}",
        context={"xs": [{"n": 1}, {"n": 14}]},
    ),
    Case(
        "filter_min_max_attr_dict",
        "{{ (xs | min(attribute='n')).n }}{{ (xs | max(attribute='n')).n }}",
        context={"xs": [{"n": 3}, {"n": 1}, {"n": 2}]},
    ),
    Case(
        "filter_unique_attr_dict",
        "{{ xs | unique(attribute='k') | map(attribute='n') | join }}",
        context={"xs": [{"k": 1, "n": "a"}, {"k": 2, "n": "b"}, {"k": 1, "n": "c"}]},
    ),
    Case(
        "filter_map_dotted_attr",
        "{{ xs | map(attribute='a.b') | join(',') }}",
        context={"xs": [{"a": {"b": 1}}, {"a": {"b": 2}}]},
    ),
    Case("filter_min_max", "{{ xs | min }}{{ xs | max }}", context={"xs": [3, 1, 2]}),
    Case("filter_abs", "{{ -3 | abs }}"),
    Case("filter_int", "{{ '42' | int + 1 }}"),
    Case("filter_float", "{{ '1.5' | float }}"),
    Case("filter_round", "{{ 2.567 | round(2) }}"),
    Case("filter_round_floor", "{{ 2.5 | round(0, 'floor') }}"),
    Case("filter_string", "{{ 5 | string ~ 'x' }}"),
    Case("filter_list", "{{ 'abc' | list | join('-') }}"),
    Case("filter_unique", "{{ xs | unique | join }}", context={"xs": [1, 1, 2]}),
    Case(
        "filter_batch",
        "{% for b in xs | batch(2) %}{{ b | join }}|{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case(
        "filter_slice",
        "{% for s in xs | slice(2) %}{{ s | join }}|{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case(
        "filter_groupby",
        "{% for g in xs | groupby('k') %}{{ g.grouper }}:{{ g.list | length }};{% endfor %}",
        context={"xs": [{"k": "a"}, {"k": "b"}, {"k": "a"}]},
    ),
    Case(
        "filter_dictsort",
        "{% for k, v in d | dictsort %}{{ k }}{{ v }}{% endfor %}",
        context={"d": {"b": 2, "a": 1}},
    ),
    Case("filter_truncate", "{{ s | truncate(9) }}", context={"s": "hello wonderful world"}),
    Case("filter_wordcount", "{{ s | wordcount }}", context={"s": "a b c"}),
    Case("filter_center", "[{{ 'ab' | center(6) }}]"),
    Case("filter_indent", "{{ s | indent(2) }}", context={"s": "a\nb"}),
    Case("filter_striptags", "{{ s | striptags }}", context={"s": "<p>Hi <b>there</b></p>"}),
    Case("filter_urlencode", "{{ s | urlencode }}", context={"s": "a b&c"}),
    Case("filter_format", "{{ '%s-%d' | format('a', 3) }}"),
    Case("filter_tojson", "{{ d | tojson }}", context={"d": {"a": [1, "<x>"]}}),
    Case(
        "filter_tojson_script_breakout",
        "{{ d | tojson }}",
        context={"d": {"a": "</script><script>alert(1)</script>"}},
    ),
    Case("filter_tojson_comment", "{{ d | tojson }}", context={"d": {"a": "<!--<script>"}}),
    Case("filter_tojson_quote_amp", "{{ d | tojson }}", context={"d": {"a": "it's a&b"}}),
    Case("filter_reverse_list", "{{ xs | reverse | join(',') }}", context={"xs": [1, 2, 3]}),
    Case(
        "filter_selectattr_object",
        "{{ xs | selectattr('on') | map(attribute='n') | join }}",
        context={"xs": [_Flag(True, "a"), _Flag(False, "b"), _Flag(True, "c")]},
    ),
    Case(
        "filter_rejectattr_dict",
        "{{ xs | rejectattr('on') | map(attribute='n') | join }}",
        context={"xs": [{"on": True, "n": "a"}, {"on": False, "n": "b"}, {"n": "c"}]},
    ),
    Case(
        "filter_selectattr_test",
        "{{ xs | selectattr('n', 'equalto', 'b') | map(attribute='n') | join }}",
        context={"xs": [{"n": "a"}, {"n": "b"}]},
    ),
    Case(
        "filter_slice_even",
        "{% for s in xs | slice(2) %}{{ s | join }}|{% endfor %}",
        context={"xs": [1, 2, 3, 4]},
    ),
    Case(
        "filter_slice_more_groups_than_items",
        "{% for s in xs | slice(4) %}{{ s | join }}|{% endfor %}",
        context={"xs": [1, 2]},
    ),
    Case(
        "filter_slice_fill",
        "{% for s in xs | slice(3, 0) %}{{ s | join('.') }}|{% endfor %}",
        context={"xs": [1, 2, 3, 4]},
    ),
    Case("filter_attr", "{{ u | attr('name') }}", context={"u": _Obj()}),
    Case("filter_wordwrap", "{{ s | wordwrap(5) }}", context={"s": "aaa bbb ccc"}),
    Case("filter_filesizeformat", "{{ 1000000 | filesizeformat }}"),
    Case(
        "filter_items",
        "{% for k, v in d | items %}{{ k }}{{ v }}{% endfor %}",
        context={"d": {"a": 1}},
    ),
    Case("filter_xmlattr", "<a{{ d | xmlattr }}>", context={"d": {"href": "/x", "id": "y"}}),
    Case("filter_count", "{{ xs | count }}", context={"xs": [1, 2]}),
    Case("filter_chain", "{{ s | trim | upper | replace('A', '4') }}", context={"s": " abc "}),
    Case("test_defined", "{{ x is defined }}{{ y is defined }}", context={"x": 1}),
    Case("test_none", "{{ x is none }}", context={"x": None}),
    Case("test_even_odd", "{{ 2 is even }}{{ 3 is odd }}"),
    Case("test_divisibleby", "{{ 9 is divisibleby 3 }}"),
    Case("test_string_number", "{{ 'a' is string }}{{ 1 is number }}"),
    Case("test_iterable_mapping", "{{ [1] is iterable }}{{ {} is mapping }}"),
    Case("test_sameas", "{{ x is sameas none }}", context={"x": None}),
    Case("test_not", "{{ 1 is not even }}"),
    Case("test_in", "{{ 1 is in [1, 2] }}"),
    Case("test_lower_upper", "{{ 'a' is lower }}{{ 'A' is upper }}"),
    Case("method_call", "{{ s.upper() }}", context={"s": "abc"}),
    Case("str_methods", "{{ s.split(',') | join('|') }}", context={"s": "a,b"}),
    Case("slice_syntax", "{{ s[1:3] }}", context={"s": "abcd"}),
    Case("negative_index", "{{ xs[-1] }}", context={"xs": [1, 2, 3]}),
    Case("range_global", "{{ range(3) | join }}"),
    Case("range_step", "{{ range(0, 10, 3) | join(',') }}"),
    Case("dict_global", "{{ dict(a=1)['a'] }}"),
    Case("filter_block", "{% filter upper %}hello{% endfilter %}"),
    Case("include", "{% include 'part.html' %}", templates={"part.html": "P{{ 1 }}"}),
    Case(
        "include_context",
        "{% set name = 'x' %}{% include 'part.html' %}",
        templates={"part.html": "[{{ name }}]"},
    ),
    Case(
        "extends_block",
        "{% extends 'base.html' %}{% block body %}child{% endblock %}",
        templates={"base.html": "<{% block body %}base{% endblock %}>"},
    ),
    Case(
        "extends_default_block",
        "{% extends 'base.html' %}",
        templates={"base.html": "<{% block body %}base{% endblock %}>"},
    ),
    Case(
        "super_call",
        "{% extends 'base.html' %}{% block body %}{{ super() }}+{% endblock %}",
        templates={"base.html": "<{% block body %}base{% endblock %}>"},
    ),
    Case("macro", "{% macro hi(n) %}Hi {{ n }}{% endmacro %}{{ hi('a') }}"),
    Case("undefined_renders_empty", "[{{ missing }}]"),
    Case("undefined_attr", "[{{ user.missing }}]", context={"user": {}}),
    Case("numbers_format", "{{ 3.0 }} {{ 10 }} {{ 1e3 }}"),
    Case("string_escapes", "{{ 'a\\nb' }}"),
    Case(
        "loop_cycle",
        "{% for x in xs %}{{ loop.cycle('o', 'e') }}{% endfor %}",
        context={"xs": [1, 2, 3]},
    ),
    Case(
        "loop_changed",
        "{% for x in xs %}{% if loop.changed(x) %}{{ x }}{% endif %}{% endfor %}",
        context={"xs": [1, 1, 2]},
    ),
    Case(
        "loop_previtem", "{% for x in xs %}{{ loop.previtem }}{% endfor %}", context={"xs": [1, 2]}
    ),
    Case(
        "break_continue",
        "{% for x in xs %}{% if x == 2 %}{% continue %}{% endif %}{% if x == 4 %}{% break %}{% endif %}{{ x }}{% endfor %}",
        context={"xs": [1, 2, 3, 4, 5]},
    ),
    Case("trailing_newline", "line\n"),
    Case("autoescape_concat", "{{ '<' ~ s }}", context={"s": ">"}),
    Case("markup_join", "{{ xs | join('<br>') }}", context={"xs": ["a", "<b>"]}),
    Case("bool_output", "{{ 1 == 1 }}"),
    Case("list_output", "{{ [1, 'a'] }}"),
    Case("dict_output", "{{ {'a': 1} }}"),
    Case("none_attr_chain", "{{ x.y if x else 'n' }}", context={"x": None}),
)

KNOWN_DIFFERENCES: dict[str, str] = {
    "autoescape": "Kida escapes a double quote as &quot;; Jinja (MarkupSafe) uses &#34;. Both are equivalent HTML.",
    "set_block_capture": "Block-capture {% set %} ... {% endset %} is not Kida syntax; use {% capture %}.",
    "filter_format": "Kida's format filter uses str.format() {} placeholders, not printf-style %s.",
    "filter_items": "Kida has no items filter; call .items() on the mapping.",
    "filter_xmlattr": "Kida's xmlattr does not add a leading space; write the space in the template.",
    "test_in": "The 'in' test is not supported; use the 'in' operator.",
    "super_call": "Kida has no super(); blocks override without calling the parent.",
    "macro": "Kida has no {% macro %}; use {% def %}.",
    "undefined_renders_empty": "Kida raises UndefinedError for undefined variables instead of rendering an empty string.",
    "undefined_attr": "Kida raises UndefinedError for a missing attribute or key.",
    "numbers_format": "Scientific-notation literals such as 1e3 are not Kida syntax.",
    "loop_changed": "loop.changed() is not part of Kida's loop object.",
    "break_continue": "Kida supports {% break %} and {% continue %} natively; Jinja needs the loopcontrols extension.",
    "trailing_newline": "Kida keeps the template's trailing newline; Jinja strips one by default.",
    "filter_join_attr": "Kida's join filter has no attribute= argument; map(attribute=...) first.",
}

SUSPECTED_BUGS: dict[str, str] = {}

_MAIN = "__main__.html"


def _render(engine: str, case: Case) -> tuple[str, str]:
    templates = {**case.templates, _MAIN: case.template}
    try:
        if engine == "jinja":
            env = jinja2.Environment(loader=jinja2.DictLoader(templates), autoescape=True)
        else:
            env = Environment(loader=DictLoader(templates), autoescape=True)
        return "ok", env.get_template(_MAIN).render(**case.context)
    except Exception as exc:
        return "error", type(exc).__name__


def _params():
    for case in CASES:
        marks = []
        if case.id in SUSPECTED_BUGS:
            marks.append(pytest.mark.xfail(reason=SUSPECTED_BUGS[case.id], strict=True))
        yield pytest.param(case, id=case.id, marks=marks)


def test_corpus_lists_are_consistent() -> None:
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids)), "duplicate case ids"
    unknown = (set(KNOWN_DIFFERENCES) | set(SUSPECTED_BUGS)) - set(ids)
    assert not unknown, f"listed ids with no case: {sorted(unknown)}"
    assert not set(KNOWN_DIFFERENCES) & set(SUSPECTED_BUGS)


@pytest.mark.parametrize("case", list(_params()))
def test_kida_matches_jinja(case: Case) -> None:
    kida_result = _render("kida", case)
    jinja_result = _render("jinja", case)
    if case.id in KNOWN_DIFFERENCES:
        assert kida_result != jinja_result, (
            f"{case.id} no longer differs from Jinja; remove it from KNOWN_DIFFERENCES"
        )
        return
    assert kida_result == jinja_result, (
        f"unexpected divergence from Jinja: kida={kida_result!r} jinja={jinja_result!r}"
    )
