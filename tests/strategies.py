"""Shared hypothesis strategies for Kida property-based testing.

Provides reusable strategies that generate structurally valid template
inputs at three abstraction levels:

- **Lexer**: Template fragments with valid delimiter patterns
- **Expressions**: Valid expression strings and their expected evaluation context
- **Filters**: Filter names and chains drawn from the built-in registry

These are building blocks -- individual test modules compose them into
property-specific strategies.
"""

from __future__ import annotations

from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Lexer strategies
# ---------------------------------------------------------------------------

# Plain text that does NOT contain kida delimiters (no { or })
# Used to test the DATA-token roundtrip invariant.
plain_text = st.text(
    alphabet=st.characters(
        blacklist_categories=("Cs",),  # no surrogates
        blacklist_characters="{}\x00",
    ),
    min_size=1,
    max_size=200,
)

# Valid kida variable expressions: {{ identifier }}
# Operator words tokenize as operators, not NAME, so they are not valid variable names here.
_OPERATOR_WORDS = frozenset({"and", "or", "not", "in", "is"})
_identifier = st.from_regex(r"[a-z_][a-z0-9_]{0,12}", fullmatch=True).filter(
    lambda name: name not in _OPERATOR_WORDS
)
kida_variable = _identifier.map(lambda name: f"{{{{ {name} }}}}")

# Valid kida comments: {# text #}
_comment_body = st.from_regex(r"[a-zA-Z0-9_ ]{0,30}", fullmatch=True)
kida_comment = _comment_body.map(lambda body: f"{{# {body} #}}")

# Template fragments: plain text interleaved with variables and comments
template_fragment = st.lists(
    st.one_of(
        plain_text.filter(lambda s: "{{" not in s and "{%" not in s and "{#" not in s),
        kida_variable,
        kida_comment,
    ),
    min_size=1,
    max_size=5,
).map("".join)

# Arbitrary bytes that might stress the lexer (fuzz-like)
arbitrary_template_source = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",)),
    min_size=0,
    max_size=300,
)

# ---------------------------------------------------------------------------
# Expression strategies
# ---------------------------------------------------------------------------

# Identifiers safe to use as variable names (avoid kida keywords)
safe_identifier = st.sampled_from(
    [
        "x",
        "y",
        "z",
        "a",
        "b",
        "val",
        "item",
        "count",
        "name",
        "data",
        "foo",
        "bar",
        "num",
        "text",
        "flag",
        "total",
        "score",
        "idx",
    ]
)

# Integer values in a safe range for arithmetic tests
safe_integer = st.integers(min_value=-10_000, max_value=10_000)

# ASCII-only lowercase strings for case-conversion roundtrips
ascii_lowercase_text = st.text(
    alphabet=st.characters(whitelist_categories=("Ll",), whitelist_characters=" "),
    min_size=0,
    max_size=50,
).filter(lambda s: s.isascii())

# ---------------------------------------------------------------------------
# Filter strategies
# ---------------------------------------------------------------------------

# Filters that are safe to apply to strings without arguments
string_safe_filters = st.sampled_from(
    [
        "upper",
        "lower",
        "trim",
        "title",
        "capitalize",
        "string",
    ]
)

# Filters safe for lists
list_safe_filters = st.sampled_from(
    [
        "length",
        "first",
        "last",
        "reverse",
        "list",
    ]
)

# Build a filter chain of 1-4 string-safe filters
string_filter_chain = st.lists(
    string_safe_filters,
    min_size=1,
    max_size=4,
).map(" | ".join)

# Sortable integer lists (no None, no mixed types)
sortable_int_list = st.lists(
    st.integers(min_value=-1000, max_value=1000),
    min_size=0,
    max_size=30,
)

# ---------------------------------------------------------------------------
# Parser-level strategies (for parse(tokenize(source)) property tests)
# ---------------------------------------------------------------------------

# Arbitrary source that may produce valid or invalid token streams.
# Parser must either produce valid AST or raise ParseError/TemplateSyntaxError.
parser_fuzz_source = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",)),
    min_size=0,
    max_size=500,
)

# Parser/formatter round-trip sources use explicit trim markers so that
# formatter-inserted indentation and line breaks do not become template data.
_format_roundtrip_text = st.text(
    alphabet="abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789",
    min_size=1,
    max_size=24,
)
_format_roundtrip_output = st.one_of(
    safe_identifier.map(lambda name: f"{{{{- {name} -}}}}"),
    safe_identifier.map(lambda name: f"{{{{-  {name}   -}}}}"),
)


def _format_roundtrip_sibling_outputs(names: list[str]) -> str:
    """Join output statements whose trim markers discard formatter layout."""
    return "\n".join(f"{{{{- {name} -}}}}" for name in names)


_format_roundtrip_siblings = st.lists(
    safe_identifier,
    min_size=2,
    max_size=3,
).map(_format_roundtrip_sibling_outputs)


def _wrap_format_roundtrip_if(
    condition: str,
    body: str,
    else_body: str | None = None,
    noncanonical_spacing: bool = False,
) -> str:
    """Wrap parser-valid bodies in trim-controlled if/else blocks."""
    opening = f"{{%if   {condition}   -%}}" if noncanonical_spacing else f"{{% if {condition} -%}}"

    if else_body is None:
        return f"{opening}\n{body}\n{{%- end -%}}"
    return f"{opening}\n{body}\n{{%- else -%}}\n{else_body}\n{{%- end -%}}"


FORMAT_ROUNDTRIP_MAX_NESTING = 4
_format_roundtrip_body = st.one_of(
    _format_roundtrip_text, _format_roundtrip_output, _format_roundtrip_siblings
)
for _ in range(FORMAT_ROUNDTRIP_MAX_NESTING - 1):
    _format_roundtrip_body = st.one_of(
        _format_roundtrip_body,
        st.builds(
            _wrap_format_roundtrip_if,
            safe_identifier,
            _format_roundtrip_body,
            noncanonical_spacing=st.booleans(),
        ),
        st.builds(
            _wrap_format_roundtrip_if,
            safe_identifier,
            _format_roundtrip_body,
            else_body=_format_roundtrip_body,
            noncanonical_spacing=st.booleans(),
        ),
    )

format_roundtrip_source = st.builds(
    _wrap_format_roundtrip_if,
    safe_identifier,
    _format_roundtrip_body,
    noncanonical_spacing=st.booleans(),
)

# ---------------------------------------------------------------------------
# E2E fuzz strategies (source -> compile -> render)
# ---------------------------------------------------------------------------

# Extended arbitrary source for E2E: may include filter chains, blocks, includes.
# Kept within limits to avoid resource exhaustion (filter chain cap, etc.).
e2e_fuzz_source = st.text(
    alphabet=st.characters(blacklist_categories=("Cs",)),
    min_size=0,
    max_size=400,
)
