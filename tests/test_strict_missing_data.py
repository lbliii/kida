"""Missing data fails loudly: it raises with the template, line and the missing name.

Kida's default is strict_undefined=True (since 0.7.0). These tests pin that no
common construct quietly renders an empty shell when a value is absent, and that
the opt-out is explicit.
"""

from __future__ import annotations

import time
import warnings
from pathlib import Path

import pytest

from kida import DictLoader, Environment, FileSystemLoader
from kida.exceptions import ErrorCode, TemplateRuntimeError, UndefinedError

LIB = "{% def card(title) %}<h1>{{ title }}</h1>{% end %}"


def make_env(**kwargs: object) -> Environment:
    return Environment(loader=DictLoader({"lib.html": LIB, "inc.html": "[{{ in_inc }}]"}), **kwargs)  # type: ignore[arg-type]


def test_strict_undefined_is_the_default() -> None:
    assert Environment().strict_undefined is True


MISSING_CASES = [
    pytest.param("{{ gone }}", {}, "gone", id="variable"),
    pytest.param("{{ user.nme }}", {"user": {"name": "a"}}, "nme", id="dict-key-typo"),
    pytest.param("{{ gone | upper }}", {}, "gone", id="through-filter"),
    pytest.param("{% if gone %}a{% else %}b{% end %}", {}, "gone", id="if-condition"),
    pytest.param("{% if d.gone %}a{% else %}b{% end %}", {"d": {}}, "gone", id="if-attribute"),
    pytest.param("{% for x in gone %}{{ x }}{% end %}", {}, "gone", id="for-iterable"),
    pytest.param("{% for x in d.gone %}{{ x }}{% end %}", {"d": {}}, "gone", id="for-attribute"),
    pytest.param(
        "{% for r in rows %}{{ r.nme }}{% end %}", {"rows": [{"name": "a"}]}, "nme", id="in-loop"
    ),
    pytest.param("{% let a = gone %}[{{ a }}]", {}, "gone", id="let"),
    pytest.param("{% set a = d.gone %}[{{ a }}]", {"d": {}}, "gone", id="set-attribute"),
    pytest.param("{{ 'a' ~ gone }}", {}, "gone", id="concat"),
    pytest.param("{{ gone | length }}", {}, "gone", id="length"),
    pytest.param("{{ {'k': gone} }}", {}, "gone", id="dict-literal"),
    pytest.param("{{ [gone] }}", {}, "gone", id="list-literal"),
    pytest.param("{{ gone | tojson }}", {}, "gone", id="tojson"),
    pytest.param("{% match gone %}{% case 1 %}a{% case _ %}b{% end %}", {}, "gone", id="match"),
    pytest.param('<a href="{{ u.href }}">x</a>', {"u": {}}, "href", id="html-attribute"),
    pytest.param("{{ d.gone |> upper }}", {"d": {}}, "gone", id="pipeline"),
    pytest.param("{% def f() %}[{{ gone }}]{% end %}{{ f() }}", {}, "gone", id="def-body"),
    pytest.param(
        "{% def f() %}[{% slot %}]{% end %}{% call f() %}{{ gone }}{% end %}",
        {},
        "gone",
        id="call-slot",
    ),
    pytest.param(
        "{% from 'lib.html' import card %}{{ card(title=gone) }}", {}, "gone", id="component-prop"
    ),
    pytest.param(
        "{% from 'lib.html' import card %}{{ card(title=u.gone) }}",
        {"u": {}},
        "gone",
        id="component-prop-attribute",
    ),
    pytest.param("{% include 'inc.html' %}", {}, "in_inc", id="include"),
    pytest.param("{% block b %}{{ gone }}{% end %}", {}, "gone", id="block"),
    pytest.param("{% cache 'k' %}{{ gone }}{% end %}", {}, "gone", id="cache-block"),
    pytest.param("{{ gone if gone else 'z' }}", {}, "gone", id="ternary-read-twice"),
    pytest.param("{% with a = gone %}{{ a }}{% end %}", {}, "gone", id="with-binding"),
    pytest.param("{% provide k = gone %}x{% end %}", {}, "gone", id="provide-value"),
]


@pytest.mark.parametrize(("source", "context", "missing"), MISSING_CASES)
def test_missing_value_raises_with_template_and_name(
    source: str, context: dict[str, object], missing: str
) -> None:
    template = make_env().from_string(source, name="page.html")
    with pytest.raises(UndefinedError) as exc:
        template.render(**context)
    text = str(exc.value)
    assert missing in text
    assert "page.html" in text or "inc.html" in text
    assert exc.value.lineno == 1 or "inc.html" in text


def test_error_reports_the_line_of_the_missing_name() -> None:
    template = make_env().from_string("line one\nline two\n{{ gone }}\n", name="page.html")
    with pytest.raises(UndefinedError) as exc:
        template.render()
    assert exc.value.lineno == 3
    assert "page.html:3" in str(exc.value)


def test_missing_value_in_a_parent_layout_names_the_layout() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "base.html": "<main>{% block body %}{% end %}</main>",
                "child.html": "{% extends 'base.html' %}{% block body %}{{ gone }}{% end %}",
            }
        )
    )
    with pytest.raises(UndefinedError, match="gone"):
        env.get_template("child.html").render()


def test_render_block_and_whole_page_both_raise() -> None:
    env = Environment(
        loader=DictLoader(
            {"f.html": "{% block a %}[{{ user.name }}]{% end %}{% block b %}[{{ other }}]{% end %}"}
        )
    )
    template = env.get_template("f.html")
    assert template.render_block("a", user={"name": "x"}) == "[x]"
    with pytest.raises(UndefinedError, match="other"):
        template.render_block("b", user={"name": "x"})
    with pytest.raises(UndefinedError, match="other"):
        template.render(user={"name": "x"})
    with pytest.raises(UndefinedError, match="user"):
        template.render_block("a")


def test_streaming_render_raises_instead_of_ending_early() -> None:
    template = make_env().from_string("before {{ gone }} after", name="page.html")
    with pytest.raises(UndefinedError, match="gone"):
        "".join(template.render_stream())


PAGE = """\
{% from 'lib.html' import card %}
<title>{{ page.title }}</title>
{% block nav %}{% for item in nav %}<a href="{{ item.href }}">{{ item.label }}</a>{% end %}{% end %}
{% block main %}{{ card(title=headline) }}{% if user.admin %}admin{% end %}{{ footer.text }}{% end %}
"""
PAGE_DATA: dict[str, object] = {
    "page": {"title": "T"},
    "nav": [{"href": "/", "label": "home"}],
    "headline": "H",
    "user": {"admin": True},
    "footer": {"text": "F"},
}


@pytest.mark.parametrize("dropped", sorted(PAGE_DATA))
def test_dropping_any_declared_value_raises_instead_of_rendering_a_shell(dropped: str) -> None:
    template = make_env().from_string(PAGE, name="page.html")
    assert "H" in template.render(**PAGE_DATA)
    data = {k: v for k, v in PAGE_DATA.items() if k != dropped}
    with pytest.raises(UndefinedError, match=dropped):
        template.render(**data)


@pytest.mark.parametrize("dropped", sorted(PAGE_DATA))
def test_dropping_a_value_a_block_reads_raises_on_a_single_block_render(dropped: str) -> None:
    template = make_env().from_string(PAGE, name="page.html")
    reads = {"nav": {"nav"}, "main": {"headline", "user", "footer"}}
    data = {k: v for k, v in PAGE_DATA.items() if k != dropped}
    for block, names in reads.items():
        if dropped in names:
            with pytest.raises(UndefinedError, match=dropped):
                template.render_block(block, **data)
        else:
            assert template.render_block(block, **data)


class TestOptOut:
    """strict_undefined=False is the documented escape hatch and keeps the old output."""

    def test_missing_attribute_renders_empty_when_not_strict(self) -> None:
        env = make_env(strict_undefined=False)
        assert env.from_string("[{{ user.nme }}]", name="p").render(user={"name": "a"}) == "[]"

    def test_missing_attribute_raises_when_strict(self) -> None:
        with pytest.raises(UndefinedError):
            make_env().from_string("[{{ user.nme }}]", name="p").render(user={"name": "a"})

    def test_missing_top_level_variable_raises_either_way(self) -> None:
        for strict in (True, False):
            with pytest.raises(UndefinedError):
                make_env(strict_undefined=strict).from_string("{{ gone }}", name="p").render()


class TestDeliberateSoftAccess:
    """These stay quiet on purpose. Each is an explicit author choice."""

    @pytest.mark.parametrize(
        ("source", "expected"),
        [
            ("{{ gone | default('x') }}", "x"),
            ("{{ gone ?? 'x' }}", "x"),
            ("{{ d?.gone ?? 'x' }}", "x"),
            ("{% if gone is defined %}y{% else %}n{% end %}", "n"),
            ("{% try %}{{ gone }}{% fallback %}FB{% end %}", "FB"),
        ],
    )
    def test_explicit_guards_do_not_raise(self, source: str, expected: str) -> None:
        assert make_env().from_string(source, name="p").render(d={}) == expected


class TestComponentCallErrors:
    """A bad component call names the component and the prop, not a compiled wrapper."""

    def render(self, call: str) -> TemplateRuntimeError:
        source = f"line one\n{{% from 'lib.html' import card %}}{call}"
        template = make_env().from_string(source, name="page.html")
        with pytest.raises(TemplateRuntimeError) as exc:
            template.render()
        return exc.value

    def test_missing_prop(self) -> None:
        err = self.render("{{ card() }}")
        text = str(err)
        assert "Component 'card'" in text
        assert "missing required prop 'title'" in text
        assert "page.html:2" in text
        assert "_def_" not in text
        assert "_globals_setup" not in text
        assert err.code is ErrorCode.COMPONENT_CALL_SIGNATURE

    def test_unknown_prop(self) -> None:
        err = self.render("{{ card('a', foo=1) }}")
        assert "unknown prop 'foo'" in str(err)
        assert "_def_" not in str(err)

    def test_too_many_positional_arguments(self) -> None:
        err = self.render("{{ card('a', 'b') }}")
        assert "Component 'card'" in str(err)
        assert "too many positional arguments" in str(err)

    def test_several_missing_props_are_all_named(self) -> None:
        env = Environment(
            loader=DictLoader({"l.html": "{% def pair(a, b) %}{{ a }}{{ b }}{% end %}"})
        )
        template = env.from_string("{% from 'l.html' import pair %}{{ pair() }}", name="p.html")
        with pytest.raises(TemplateRuntimeError) as exc:
            template.render()
        assert "'a'" in str(exc.value)
        assert "'b'" in str(exc.value)
        assert "props" in str(exc.value)

    def test_unrelated_type_errors_are_not_rewritten(self) -> None:
        template = make_env().from_string("{{ range('x') | list }}", name="p.html")
        with pytest.raises(TemplateRuntimeError) as exc:
            template.render()
        assert "Component" not in str(exc.value)


def test_attribute_of_a_none_value_is_not_blamed_on_str() -> None:
    template = make_env().from_string("{{ u.x.y }}", name="p.html")
    with pytest.raises(UndefinedError) as exc:
        template.render(u={"x": None})
    text = str(exc.value)
    assert "None or empty" in text
    assert "str.y" not in text
    assert "str.join" not in text


class TestBlocksThatOverrideNothing:
    """A child block the parent does not have never renders. It must not be silent."""

    @staticmethod
    def blocks(env: Environment, name: str) -> list[str]:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            template = env.get_template(name)
        return [w.message for w in template.warnings if w.code is ErrorCode.BLOCK_NOT_IN_PARENT]

    @pytest.fixture
    def env(self) -> Environment:
        return Environment(
            loader=DictLoader(
                {
                    "base.html": "<main>{% block body %}{% end %}</main>{% block foot %}F{% end %}",
                    "mid.html": "{% extends 'base.html' %}{% block sidebar %}S{% end %}",
                    "typo.html": "{% extends 'base.html' %}{% block bodyy %}hi{% end %}",
                    "ok.html": "{% extends 'base.html' %}{% block body %}hi{% end %}",
                    "deep.html": "{% extends 'mid.html' %}{% block sidebar %}x{% end %}{% block foot %}y{% end %}",
                    "gone.html": "{% extends 'nope.html' %}{% block body %}hi{% end %}",
                    "self.html": "{% extends 'self.html' %}{% block body %}hi{% end %}",
                    "loop_a.html": "{% extends 'loop_b.html' %}{% block x %}1{% end %}",
                    "loop_b.html": "{% extends 'loop_a.html' %}{% block y %}2{% end %}",
                }
            )
        )

    def test_typo_in_block_name_warns_with_parent_and_choices(self, env: Environment) -> None:
        found = self.blocks(env, "typo.html")
        assert len(found) == 1
        assert "'bodyy'" in found[0]
        assert "base.html" in found[0]
        assert "body" in found[0]
        assert "foot" in found[0]

    def test_matching_block_is_silent(self, env: Environment) -> None:
        assert self.blocks(env, "ok.html") == []

    def test_blocks_from_any_ancestor_count(self, env: Environment) -> None:
        assert self.blocks(env, "deep.html") == []

    def test_warning_carries_the_line_of_the_block(self) -> None:
        env = Environment(
            loader=DictLoader(
                {
                    "base.html": "{% block body %}{% end %}",
                    "c.html": "{% extends 'base.html' %}\n\n{% block nope %}x{% end %}",
                }
            )
        )
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            template = env.get_template("c.html")
        (found,) = [w for w in template.warnings if w.code is ErrorCode.BLOCK_NOT_IN_PARENT]
        assert found.lineno == 3
        assert found.template_name == "c.html"

    def test_it_is_emitted_as_a_python_warning_too(self, env: Environment) -> None:
        with pytest.warns(UserWarning, match="does not override anything"):
            env.get_template("typo.html")

    def test_missing_parent_is_left_to_render_time(self, env: Environment) -> None:
        assert self.blocks(env, "gone.html") == []

    def test_self_and_circular_extends_do_not_recurse(self, env: Environment) -> None:
        assert self.blocks(env, "self.html") == []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            env.get_template("loop_a.html")

    def test_renaming_a_parent_block_flags_the_child_on_next_load(self, tmp_path: Path) -> None:
        (tmp_path / "base.html").write_text("{% block body %}{% end %}")
        (tmp_path / "child.html").write_text("{% extends 'base.html' %}{% block body %}hi{% end %}")
        env = Environment(loader=FileSystemLoader(str(tmp_path)))
        assert self.blocks(env, "child.html") == []
        time.sleep(0.01)
        (tmp_path / "base.html").write_text("{% block content %}{% end %}")
        found = self.blocks(env, "child.html")
        assert len(found) == 1
        assert "'body'" in found[0]
