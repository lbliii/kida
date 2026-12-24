"""Plume-style fuzzing for Kida layouts rendered with typed data.

A Plume page (one file: typed TOML data, a Kida layout, declared interactions)
hands Kida exactly this shape of work: a self-contained layout, compiled in a
``SandboxedEnvironment(autoescape=True, validate_calls=True, strict_undefined=True)``,
rendered with a context whose values have known types. This module fuzzes that
shape without depending on the Plume package.

Three input levels, each with its own contract:

* valid      -> renders, and every referenced data value shows up in the output
* near-valid -> a typo'd field, a missing name, a wrong type: fails loudly with a
                TemplateError that points at the line and names the problem
* garbage    -> arbitrary text and mutated seeds: renders or raises a TemplateError,
                never any other exception type

Oracles that catch silent wrong output: whole render versus render_block,
source compile versus the bytecode cache, and serial versus concurrent renders
(the free-threaded build runs this module in CI).

Seed cases are the sharp edges found while writing the first Plume pages.
Edge cases are keyed to the catalog in ``EDGE_CASES`` so coverage can ratchet.
"""

from __future__ import annotations

import html
import re
import string
import warnings
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pytest
from hypothesis import assume, given
from hypothesis import strategies as st

from kida import (
    DictLoader,
    Environment,
    SandboxedEnvironment,
    TemplateError,
    TemplateSyntaxError,
    UndefinedError,
)
from kida.bytecode_cache import BytecodeCache
from kida.dialect_manifest import syntax_document
from kida.lexer import LexerError
from tests.fuzz_budget import fuzz_settings

# The documented failure surface. Anything else escaping compile or render is a bug.
# LexerError is not yet a TemplateError; docs/audit/diagnostics-inventory.md tracks that
# gap, and test_lexer_errors_are_template_errors flips when it closes.
DOCUMENTED_ERRORS: tuple[type[BaseException], ...] = (TemplateError, LexerError)

_FUZZ = fuzz_settings(150)
_HEAVY_40 = fuzz_settings(40, weight=5)  # one cache directory per example
_HEAVY_30 = fuzz_settings(30, weight=5)  # 32 threads per example


def plume_env(**kwargs: object) -> SandboxedEnvironment:
    """The environment a Plume reader compiles layouts in."""
    return SandboxedEnvironment(
        autoescape=True, validate_calls=True, strict_undefined=True, **kwargs
    )


def compile_quiet(env: SandboxedEnvironment, source: str, name: str = "page.html"):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return env.from_string(source, name=name)


# ---------------------------------------------------------------------------
# Edge-case catalog, keyed to the Plume spec section each case exercises.
# A coverage report counts which keys a run hit; the floor only goes up.
# ---------------------------------------------------------------------------

EDGE_CASES: dict[str, str] = {
    "layout.declared-names": "spec 5.3: a missing top-level name fails loudly",
    "layout.record-fields": "spec 5.3: a misspelled record field fails loudly, even in a loop",
    "layout.blocks": "spec 5.4: render_block agrees with the whole render",
    "layout.let-filter": "spec 13.1: a top-level let with a filter survives render_block",
    "layout.reserved-globals": "spec 4: a data name that shadows a Kida global",
    "layout.numbers": "Kida literals the way authors write them (.25)",
    "layout.at-lines": "spec 2: column-0 @ lines are plain layout text to Kida",
    "layout.escaping": "spec 5.2: data is escaped by default",
    "data.optional": "spec 4: optional record fields render as empty, not as a crash",
    "cache.parity": "milestone 3: the compiled cache renders the same page",
    "threads.parity": "free-threaded hosts render the same page concurrently",
}

# Kida's own dialect listing drives which filters the generator may use, so a
# filter that disappears from the dialect fails here instead of silently shrinking coverage.
_DIALECT = syntax_document()
_DIALECT_FILTERS = {f["name"] for f in _DIALECT["filters"]}
_STR_FILTERS = [
    f for f in ("upper", "lower", "title", "trim", "capitalize", "escape") if f in _DIALECT_FILTERS
]
_LIST_FILTERS = [f for f in ("length", "first", "last", "sort", "reverse") if f in _DIALECT_FILTERS]


def test_generator_filters_exist_in_the_dialect_listing() -> None:
    assert len(_STR_FILTERS) == 6
    assert len(_LIST_FILTERS) == 5


# ---------------------------------------------------------------------------
# Typed data, Plume-style: scalars, optional fields and lists of records.
# ---------------------------------------------------------------------------

_KEYWORDS = {
    "and",
    "or",
    "not",
    "in",
    "is",
    "if",
    "else",
    "for",
    "true",
    "false",
    "none",
    "loop",
    "page",
}
_RESERVED = _KEYWORDS | set(plume_env().globals)

data_name = st.from_regex(r"[a-z][a-z0-9_]{1,8}", fullmatch=True).filter(
    lambda n: n not in _RESERVED
)
field_name = st.from_regex(r"[a-z][a-z]{2,7}", fullmatch=True).filter(lambda n: n not in _RESERVED)

# Text that survives escaping recognisably: letters, digits and HTML-special characters.
plain_value = st.text(
    alphabet=string.ascii_letters + string.digits + " <>&\"'", min_size=1, max_size=12
).filter(lambda s: s.strip() != "")


@dataclass(frozen=True)
class Record:
    fields: tuple[str, ...]
    optional: str | None  # one field that may be None


Page = tuple[str, dict[str, object], list[str], str]


@st.composite
def typed_page(draw: st.DrawFn) -> Page:
    """A valid layout, its typed context, the fragments that must appear, and its block name."""
    title_name, list_name, flag_name = draw(
        st.lists(data_name, min_size=3, max_size=3, unique=True)
    )
    fields = tuple(draw(st.lists(field_name, min_size=1, max_size=3, unique=True)))
    record = Record(fields, draw(st.one_of(st.none(), st.sampled_from(fields))))
    items = []
    for _ in range(draw(st.integers(0, 4))):
        row: dict[str, object] = {f: draw(plain_value) for f in record.fields}
        if record.optional is not None and draw(st.booleans()):
            row[record.optional] = None
        items.append(row)
    title = draw(plain_value)
    flag = draw(st.booleans())
    str_filter = draw(st.sampled_from(_STR_FILTERS))
    list_filter = draw(st.sampled_from(_LIST_FILTERS))
    shown = draw(st.sampled_from(record.fields))

    lines = [
        "<main>",
        f"<h1>{{{{ {title_name} }}}}</h1>",
        f'<p class="x">{{{{ {title_name} | {str_filter} }}}}</p>',
        f"{{% block listing %}}<ul>{{% for row in {list_name} %}}<li>{{{{ row.{shown} }}}}</li>{{% end %}}</ul>{{% end %}}",
        f"<p>{{{{ {list_name} | {list_filter} if {list_name} else '' }}}}</p>",
        f"{{% if {flag_name} %}}<em>on</em>{{% else %}}<em>off</em>{{% end %}}",
        "</main>",
    ]
    ctx: dict[str, object] = {title_name: title, list_name: items, flag_name: flag}
    expected = [html.escape(title, quote=True), "<em>on</em>" if flag else "<em>off</em>"]
    for row in items:
        value = row[shown]
        if value is not None:
            expected.append(f"<li>{html.escape(str(value), quote=True)}</li>")
    return "\n".join(lines), ctx, expected, "listing"


def _escaped_variants(fragment: str) -> set[str]:
    """Kida may spell an escaped quote as &#x27; &#39; &quot; or &#34;; accept each."""
    a = fragment.replace("&#x27;", "&#39;")
    return {fragment, a, a.replace("&quot;", "&#34;"), fragment.replace("&quot;", "&#34;")}


def _assert_contains(out: str, fragment: str) -> None:
    assert any(v in out for v in _escaped_variants(fragment)), f"{fragment!r} missing from {out!r}"


# ---------------------------------------------------------------------------
# Level 1: valid pages render, and every referenced value reaches the output.
# ---------------------------------------------------------------------------


class TestValidPages:
    @_FUZZ
    @given(page=typed_page())
    def test_referenced_data_reaches_the_output(self, page: Page) -> None:
        """layout.escaping: every value shows up, escaped."""
        source, ctx, expected, _ = page
        out = compile_quiet(plume_env(), source).render(**ctx)
        for fragment in expected:
            _assert_contains(out, fragment)

    @_FUZZ
    @given(page=typed_page())
    def test_render_block_agrees_with_the_whole_render(self, page: Page) -> None:
        """layout.blocks"""
        source, ctx, _, block = page
        template = compile_quiet(plume_env(), source)
        assert template.render_block(block, **ctx) in template.render(**ctx)

    @_HEAVY_40
    @given(page=typed_page())
    def test_bytecode_cache_renders_the_same_page(
        self, page: Page, tmp_path_factory: pytest.TempPathFactory
    ) -> None:
        """cache.parity: the first run writes the cache, the second loads it."""
        source, ctx, _, block = page
        cache_dir = tmp_path_factory.mktemp("kida-cache")
        outputs = []
        for _ in range(2):
            env = plume_env(
                loader=DictLoader({"page.html": source}),
                bytecode_cache=BytecodeCache(Path(cache_dir)),
            )
            template = env.get_template("page.html")
            outputs.append((template.render(**ctx), template.render_block(block, **ctx)))
        assert any(Path(cache_dir).iterdir())
        assert outputs[0] == outputs[1]

    @_HEAVY_30
    @given(page=typed_page())
    def test_concurrent_renders_match_the_serial_render(self, page: Page) -> None:
        """threads.parity"""
        source, ctx, _, _ = page
        template = compile_quiet(plume_env(), source)
        serial = template.render(**ctx)
        with ThreadPoolExecutor(max_workers=8) as pool:
            results = list(pool.map(lambda _: template.render(**ctx), range(32)))
        assert set(results) == {serial}


# ---------------------------------------------------------------------------
# Level 2: near-valid pages fail loudly and point at the problem.
# ---------------------------------------------------------------------------


class TestNearValidPages:
    @_FUZZ
    @given(page=typed_page(), data=st.data())
    def test_misspelled_record_field_names_the_field(self, page: Page, data: st.DataObject) -> None:
        """layout.record-fields"""
        source, ctx, _, _ = page
        rows = next(v for v in ctx.values() if isinstance(v, list))
        assume(rows)
        shown = re.search(r"row\.(\w+)", source)
        assert shown is not None
        typo = shown.group(1) + data.draw(st.sampled_from(["x", "s", "_"]))
        # Dotted lookup falls back to real dictionary methods (e.g. row.key -> row.keys),
        # the same known limit the limits fuzz excludes via its _FIELD filter.
        assume(not hasattr(dict, typo))
        broken = source.replace(f"row.{shown.group(1)}", f"row.{typo}")
        with pytest.raises(UndefinedError) as info:
            compile_quiet(plume_env(), broken).render(**ctx)
        assert typo in str(info.value)

    @_FUZZ
    @given(page=typed_page(), data=st.data())
    def test_missing_name_is_named(self, page: Page, data: st.DataObject) -> None:
        """layout.declared-names"""
        source, ctx, _, _ = page
        dropped = data.draw(st.sampled_from(sorted(ctx)))
        rest = {k: v for k, v in ctx.items() if k != dropped}
        with pytest.raises(UndefinedError) as info:
            compile_quiet(plume_env(), source).render(**rest)
        assert dropped in str(info.value)

    @_FUZZ
    @given(page=typed_page(), wrong=st.one_of(st.integers(), st.booleans()))
    def test_a_scalar_where_a_list_belongs_fails_loudly(self, page: Page, wrong: object) -> None:
        source, ctx, _, _ = page
        name = next(k for k, v in ctx.items() if isinstance(v, list))
        with pytest.raises(DOCUMENTED_ERRORS):
            compile_quiet(plume_env(), source).render(**{**ctx, name: wrong})

    @_FUZZ
    @given(page=typed_page(), data=st.data())
    def test_an_unclosed_block_reports_a_line_inside_the_layout(
        self, page: Page, data: st.DataObject
    ) -> None:
        source, _, _, _ = page
        closers = [m.start() for m in re.finditer(r"\{% end %\}", source)]
        cut = data.draw(st.sampled_from(closers))
        broken = source[:cut] + source[cut + len("{% end %}") :]
        with pytest.raises(TemplateSyntaxError) as info:
            compile_quiet(plume_env(), broken)
        lineno = getattr(info.value, "lineno", None)
        assert lineno is not None and 1 <= lineno <= broken.count("\n") + 1


# ---------------------------------------------------------------------------
# Level 3: garbage and mutated seeds never escape the documented error surface.
# ---------------------------------------------------------------------------

_SEED_LAYOUTS = [
    "<main>{% for t in tasks %}<li>{{ t.title }}</li>{% end %}</main>",
    "{% let n = xs | length %}{% block b %}<p>{{ n }}</p>{% end %}",
    "{% def card(title: str) %}<h2>{{ title }}</h2>{% end %}{{ card(title=heading) }}",
    "<pre>\n@dataclass\nclass A: pass\n</pre>{{ heading | upper }}",
    "{% if flag %}{{ heading }}{% else %}-{% end %}<p>{{ 0.25 * 4 }}</p>",
]
_SEED_CTX: dict[str, object] = {
    "tasks": [{"title": "a"}],
    "xs": [1, 2],
    "heading": "h",
    "flag": True,
}
_FRAGMENTS = [
    "{{",
    "}}",
    "{%",
    "%}",
    "{#",
    "#}",
    "{% end %}",
    "|",
    ".",
    "(",
    ")",
    "@",
    "\n",
    "'",
    '"',
    "{% block x %}",
]


def _render_or_documented_error(source: str, ctx: dict[str, object]) -> None:
    try:
        template = compile_quiet(plume_env(), source)
        template.render(**ctx)
        for block in template.list_blocks():
            template.render_block(block, **ctx)
    except DOCUMENTED_ERRORS:
        pass


@st.composite
def mutated_seed(draw: st.DrawFn) -> str:
    source = draw(st.sampled_from(_SEED_LAYOUTS))
    for _ in range(draw(st.integers(1, 4))):
        pos = draw(st.integers(0, len(source)))
        op = draw(st.sampled_from(["insert", "delete", "duplicate"]))
        if op == "insert":
            source = source[:pos] + draw(st.sampled_from(_FRAGMENTS)) + source[pos:]
        elif op == "delete":
            source = source[:pos] + source[pos + draw(st.integers(1, 6)) :]
        else:
            source = source[:pos] + source[pos : pos + 8] + source[pos:]
    return source


class TestGarbage:
    @_FUZZ
    @given(source=mutated_seed())
    def test_mutated_seeds_raise_only_documented_errors(self, source: str) -> None:
        _render_or_documented_error(source, _SEED_CTX)

    @_FUZZ
    @given(source=st.text(alphabet=st.characters(blacklist_categories=("Cs",)), max_size=200))
    def test_random_text_raises_only_documented_errors(self, source: str) -> None:
        _render_or_documented_error(source, _SEED_CTX)

    @_FUZZ
    @given(
        source=st.lists(
            st.sampled_from([*_FRAGMENTS, "x", "t.title", "for", "in", "tasks"]), max_size=20
        ).map("".join)
    )
    def test_delimiter_soup_raises_only_documented_errors(self, source: str) -> None:
        _render_or_documented_error(source, _SEED_CTX)


# ---------------------------------------------------------------------------
# Seed cases: the sharp edges from the first Plume pages that live in Kida.
# ---------------------------------------------------------------------------


class TestSeedCases:
    def test_plain_environment_names_a_misspelled_field(self) -> None:
        """layout.record-fields: the unsandboxed strict environment already raises."""
        template = compile_quiet(
            Environment(autoescape=True, strict_undefined=True),
            "{% for t in tasks %}{{ t.titel }}{% end %}",
        )
        with pytest.raises(UndefinedError, match="title"):
            template.render(tasks=[{"title": "a"}])

    def test_misspelled_field_in_a_loop_raises_in_the_sandbox(self) -> None:
        """layout.record-fields: the sandbox reports the typo and suggests the field."""
        template = compile_quiet(plume_env(), "{% for t in tasks %}{{ t.titel }}{% end %}")
        with pytest.raises(UndefinedError, match="title"):
            template.render(tasks=[{"title": "a"}])

    def test_optional_field_still_renders_empty(self) -> None:
        """data.optional: a present-but-None field is not a typo."""
        template = compile_quiet(plume_env(), "[{% for t in tasks %}{{ t.due }}{% end %}]")
        assert template.render(tasks=[{"due": None}]) == "[]"

    def test_default_filter_still_covers_a_missing_field(self) -> None:
        template = compile_quiet(plume_env(), "{{ t.due | default('none') }}")
        assert template.render(t={}) == "none"

    def test_top_level_let_with_a_filter_survives_render_block(self) -> None:
        """layout.let-filter: render_block used to raise NameError for _ls."""
        template = compile_quiet(
            plume_env(), "{% let n = xs | length %}{% block b %}<p>{{ n }}</p>{% end %}"
        )
        assert template.render_block("b", xs=[1, 2, 3]) == "<p>3</p>"

    def test_leading_dot_number_fails_at_the_dot(self) -> None:
        """layout.numbers: .25 is not a Kida literal; the error must point at it."""
        with pytest.raises(TemplateSyntaxError) as info:
            compile_quiet(plume_env(), "<p>\n{{ x * .25 }}</p>")
        assert info.value.lineno == 2

    @pytest.mark.xfail(
        strict=True, reason="finding: the hint says 'Expected a value' instead of suggesting 0.25"
    )
    def test_leading_dot_number_hint_suggests_a_leading_zero(self) -> None:
        with pytest.raises(TemplateSyntaxError) as info:
            compile_quiet(plume_env(), "{{ x * .25 }}")
        assert "0.25" in str(info.value)

    def test_data_named_like_a_global_fails_loudly(self) -> None:
        """layout.reserved-globals: a context value named range shadows the global."""
        template = compile_quiet(plume_env(), "{% for i in range(2) %}{{ i }}{% end %}")
        with pytest.raises(TemplateError):
            template.render(range=[9, 9])

    @pytest.mark.xfail(
        strict=True,
        reason="finding: the error says the list is not callable, not that range is shadowed",
    )
    def test_data_named_like_a_global_says_so(self) -> None:
        template = compile_quiet(plume_env(), "{% for i in range(2) %}{{ i }}{% end %}")
        with pytest.raises(TemplateError, match="shadow"):
            template.render(range=[9, 9])

    @pytest.mark.xfail(
        strict=True, reason="finding: a loop over None renders nothing, even with strict_undefined"
    )
    def test_a_loop_over_none_fails_loudly(self) -> None:
        template = compile_quiet(
            plume_env(), "<ul>{% for t in tasks %}<li>{{ t }}</li>{% end %}</ul>"
        )
        with pytest.raises(TemplateError):
            template.render(tasks=None)

    @pytest.mark.xfail(
        strict=True, reason="known gap: LexerError is not a TemplateError (diagnostics inventory)"
    )
    def test_lexer_errors_are_template_errors(self) -> None:
        with pytest.raises(TemplateError):
            compile_quiet(plume_env(), "{{ 'unterminated }}")

    def test_column_zero_at_lines_are_plain_text(self) -> None:
        """layout.at-lines: Kida passes them through; splitting sections is the reader's job."""
        source = "<pre>\n@dataclass\n@media x\n</pre>"
        assert compile_quiet(plume_env(), source).render() == source

    def test_data_is_escaped(self) -> None:
        assert (
            compile_quiet(plume_env(), "{{ s }}").render(s="<b>&</b>") == "&lt;b&gt;&amp;&lt;/b&gt;"
        )


def test_every_catalog_key_has_a_case() -> None:
    """The ratchet: each catalog key is named by at least one test docstring in this module."""
    source = Path(__file__).read_text(encoding="utf-8")
    body = source.split("\n}\n", 1)[1]
    missing = {key for key in EDGE_CASES if key not in body}
    assert not missing, f"catalog keys with no case: {sorted(missing)}"


def test_missing_field_strictness_is_local_to_the_sandbox_environment() -> None:
    source = "{% block row %}[{{ item.nope }}]{% end %}"
    strict = plume_env().from_string(source, name="card.html")
    relaxed = SandboxedEnvironment(strict_undefined=False).from_string(source)
    with pytest.raises(UndefinedError, match="nope"):
        strict.render_block("row", item={})
    assert relaxed.render(item={}) == "[]"
    assert strict.render(item={"nope": None}) == "[]"
    assert plume_env().from_string("{{ item?.nope ?? 'ok' }}").render(item={}) == "ok"
