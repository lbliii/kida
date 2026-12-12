"""Build the ``kida.syntax/1`` manifest from the live parser and runtime registries.

``kida syntax`` and ``kida --version --json`` are the only importers. Importing
``kida`` does not load this module, so the render path stays the same size.

Tag names come from ``_BLOCK_PARSERS``. Each tag still needs a one-line
argument shape in ``STATEMENT_ARGUMENTS``; a new tag without that entry fails
here. Closers are read from the parser method: ``{% end %}`` when the method
accepts the unified closer, and the method's own end tag when it does not
(``{% raw %}`` closes with ``{% endraw %}``).

A later Bangle file format reuses this manifest to tell an agent which Kida
syntax is valid.
"""

from __future__ import annotations

import ast
import hashlib
import inspect
import json
import re
import textwrap
from typing import TYPE_CHECKING, Any, Literal, TypedDict, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

SYNTAX_SCHEMA = "kida.syntax/1"
PROMPT_LINE_BUDGET = 80

__all__ = [
    "PROMPT_LINE_BUDGET",
    "SYNTAX_SCHEMA",
    "canonical_json",
    "dialect_digest",
    "render_prompt",
    "render_syntax_json",
    "syntax_document",
]

# One-line argument shapes. Keys must match ``_BLOCK_PARSERS`` exactly.
# Names are not listed here on purpose: the registry is the source of tag names.
STATEMENT_ARGUMENTS: dict[str, str] = {
    "async": "{% async for item in items %}...{% end %}",
    "block": "{% block name %}...{% end %}",
    "break": "{% break %}",
    "cache": "{% cache key %}...{% end %}",
    "call": "{% call name(args) %}...{% end %}",
    "capture": "{% capture name %}...{% end %}",
    "continue": "{% continue %}",
    "def": "{% def name(params) %}...{% end %}",
    "embed": '{% embed "file.html" %}...{% end %}',
    "export": "{% export target = expr %}",
    "extends": '{% extends "base.html" %}',
    "filter": "{% filter name %}...{% end %}",
    "flush": "{% flush %}",
    "for": "{% for item in items %}...{% end %}",
    "fragment": "{% fragment name %}...{% end %}",
    "from": '{% from "file.html" import name %}',
    "globals": "{% globals %}...{% end %}",
    "if": "{% if expr %}...{% end %}",
    "import": '{% import "file.html" as name %}',
    "imports": "{% imports %}...{% end %}",
    "include": '{% include "file.html" [with context] [ignore missing] %}',
    "let": "{% let target = expr %}",
    "match": "{% match expr %}{% case pattern %}...{% end %}",
    "promote": "{% promote target = expr %}",
    "provide": "{% provide key = expr %}...{% end %}",
    "push": '{% push "name" %}...{% end %}',
    "raw": "{% raw %}...{% endraw %}",
    "region": "{% region name(params) %}...{% end %}",
    "set": "{% set target = expr %}",
    "slot": "{% slot name %}...{% end %}",
    "spaceless": "{% spaceless %}...{% end %}",
    "stack": '{% stack "name" %}',
    "template": "{% template name: Type %}",
    "trans": "{% trans %}...{% end %}",
    "try": "{% try %}...{% fallback %}...{% end %}",
    "unless": "{% unless expr %}...{% end %}",
    "while": "{% while expr %}...{% end %}",
    "with": "{% with target = expr %}...{% end %}",
    "yield": "{% yield [name] %}",
}

_END_KEYWORD = re.compile(r"end(?:[a-z]+)?\Z")
_SKIP_METHODS = frozenset(
    {
        "_parse_and",
        "_parse_block_modifier_literal",
        "_parse_block_modifiers",
        "_parse_body",
        "_parse_call_args",
        "_parse_expression",
        "_parse_for_target",
        "_parse_let_bindings",
        "_parse_let_params",
        "_parse_not",
        "_parse_null_coalesce",
        "_parse_null_coalesce_no_ternary",
        "_parse_or",
        "_parse_primary",
        "_parse_tuple_or_expression",
        "_parse_tuple_or_name",
        "_parse_tuple_or_null_coalesce_no_ternary",
        "_parse_type_annotation",
        "_parse_type_annotation_inner",
    }
)


class StatementEntry(TypedDict):
    name: str
    closer: str | None
    arguments: str


class TrapEntry(TypedDict):
    kind: Literal["keyword", "shape"]
    name: str
    shape: str | None
    code: str | None
    message: str


class CallableEntry(TypedDict):
    name: str
    signature: str


class ErrorEntry(TypedDict):
    code: str
    name: str
    docs_url: str


class SyntaxDocument(TypedDict):
    schema: str
    dialect_id: str
    statements: list[StatementEntry]
    traps: list[TrapEntry]
    filters: list[CallableEntry]
    tests: list[CallableEntry]
    globals: list[CallableEntry]
    errors: list[ErrorEntry]


def syntax_document() -> SyntaxDocument:
    """Build one ``kida.syntax/1`` document from the registries."""
    import kida.parser.statements as statements
    from kida.dialect import DIALECT_ID
    from kida.environment.core import Environment
    from kida.environment.filters import DEFAULT_FILTERS
    from kida.environment.tests import DEFAULT_TESTS
    from kida.exceptions import ErrorCode
    from kida.parser.core import Parser
    from kida.parser.errors import JINJA2_TRAPS, TAG_SHAPE_TRAPS

    parsers: Mapping[str, str] = statements._BLOCK_PARSERS
    missing = sorted(set(parsers) - set(STATEMENT_ARGUMENTS))
    extra = sorted(set(STATEMENT_ARGUMENTS) - set(parsers))
    if missing or extra:
        raise ValueError(
            "statement argument shapes must match the parser registry. "
            f"missing={missing} extra={extra}"
        )

    closers: dict[str, str | None] = {}
    statement_rows: list[StatementEntry] = []
    for name in sorted(parsers):
        method_name = parsers[name]
        if method_name not in closers:
            closers[method_name] = _closer_from_method(Parser, method_name)
        statement_rows.append(
            {
                "name": name,
                "closer": closers[method_name],
                "arguments": STATEMENT_ARGUMENTS[name],
            }
        )

    traps: list[TrapEntry] = [
        {
            "kind": "keyword",
            "name": name,
            "shape": None,
            "code": None,
            "message": JINJA2_TRAPS[name],
        }
        for name in sorted(JINJA2_TRAPS)
    ]
    shape_rows: list[TrapEntry] = [
        {
            "kind": "shape",
            "name": trap.tag,
            "shape": trap.shape,
            "code": trap.code.value,
            "message": trap.message,
        }
        for trap in sorted(TAG_SHAPE_TRAPS.values(), key=lambda item: (item.tag, item.shape))
    ]
    traps.extend(shape_rows)

    return {
        "schema": SYNTAX_SCHEMA,
        "dialect_id": DIALECT_ID,
        "statements": statement_rows,
        "traps": traps,
        "filters": _callable_entries(DEFAULT_FILTERS),
        "tests": _callable_entries(DEFAULT_TESTS),
        "globals": _callable_entries(dict(Environment().globals)),
        "errors": [
            {"code": code.value, "name": code.name, "docs_url": code.docs_url}
            for code in sorted(ErrorCode, key=lambda item: item.value)
        ],
    }


def canonical_json(document: SyntaxDocument) -> str:
    """Serialize ``document`` with sorted keys and no insignificant whitespace.

    The trailing newline is part of the hashed bytes. ``dialect_digest`` is
    the sha256 of this UTF-8 text. Pretty ``kida syntax --json`` is a different
    encoding of the same document and is not the digest input.
    """
    text = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    return text + "\n"


def dialect_digest(document: SyntaxDocument | None = None) -> str:
    """Return the sha256 hex digest of the canonical syntax document."""
    doc = syntax_document() if document is None else document
    return hashlib.sha256(canonical_json(doc).encode("utf-8")).hexdigest()


def render_syntax_json(document: SyntaxDocument | None = None) -> str:
    """Pretty-print ``kida.syntax/1`` with sorted keys and a trailing newline."""
    doc = syntax_document() if document is None else document
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def render_prompt(document: SyntaxDocument | None = None) -> str:
    """Render the agent cheat sheet. Raises if it exceeds ``PROMPT_LINE_BUDGET``."""
    doc = syntax_document() if document is None else document
    lines = _prompt_lines(doc, dialect_digest(doc))
    if len(lines) > PROMPT_LINE_BUDGET:
        raise ValueError(
            f"kida syntax --prompt is {len(lines)} lines; the budget is {PROMPT_LINE_BUDGET}"
        )
    return "\n".join(lines) + "\n"


def _callable_entries(registry: Mapping[str, Any]) -> list[CallableEntry]:
    return [
        {"name": name, "signature": _format_signature(registry[name])} for name in sorted(registry)
    ]


def _format_signature(func: object) -> str:
    if not callable(func):
        return "(...)"
    try:
        signature = inspect.signature(cast("Callable[..., Any]", func))
    except TypeError, ValueError:
        return "(...)"
    parts: list[str] = []
    positional_only: list[str] = []
    saw_star = False
    for param in signature.parameters.values():
        rendered = _format_param(param)
        if param.kind is inspect.Parameter.POSITIONAL_ONLY:
            positional_only.append(rendered)
            continue
        if positional_only:
            parts.extend(positional_only)
            parts.append("/")
            positional_only = []
        if param.kind is inspect.Parameter.VAR_POSITIONAL:
            saw_star = True
        elif param.kind is inspect.Parameter.KEYWORD_ONLY and not saw_star:
            parts.append("*")
            saw_star = True
        parts.append(rendered)
    if positional_only:
        parts.extend(positional_only)
        parts.append("/")
    return "(" + ", ".join(parts) + ")"


def _format_param(param: inspect.Parameter) -> str:
    if param.kind is inspect.Parameter.VAR_POSITIONAL:
        text = f"*{param.name}"
    elif param.kind is inspect.Parameter.VAR_KEYWORD:
        text = f"**{param.name}"
    else:
        text = param.name
    if param.default is not inspect.Parameter.empty:
        text += "=" + _format_default(param.default)
    return text


def _format_default(value: object) -> str:
    if value is None or isinstance(value, (str, bool, int, float)):
        return repr(value)
    if isinstance(value, tuple) and all(
        item is None or isinstance(item, (str, bool, int, float)) for item in value
    ):
        return repr(value)
    return "..."


def _closer_from_method(
    cls: type[Any], method_name: str, seen: set[str] | None = None
) -> str | None:
    """Return the closer a parser method accepts, or None when the tag has no body."""
    seen = set() if seen is None else seen
    if method_name in seen:
        return None
    seen.add(method_name)
    method = getattr(cls, method_name, None)
    if not inspect.isfunction(method):
        raise ValueError(f"{method_name} is not a parser function")
    unified, ends, callees = _scan_method(method, method_name)
    for callee in callees:
        child = _closer_from_method(cls, callee, seen)
        if child == "{% end %}":
            unified = True
        elif child is not None:
            ends.add(child.removeprefix("{% ").removesuffix(" %}"))
    if unified or "end" in ends:
        return "{% end %}"
    specific = {word for word in ends if word != "end"}
    if not specific:
        return None
    if len(specific) == 1:
        return "{% " + next(iter(specific)) + " %}"
    raise ValueError(
        f"{method_name} closes with more than one tag and no {{% end %}}: {sorted(specific)}"
    )


def _scan_method(method: Callable[..., Any], method_name: str) -> tuple[bool, set[str], list[str]]:
    try:
        source = textwrap.dedent(inspect.getsource(method))
        tree = ast.parse(source)
    except (OSError, SyntaxError, TypeError) as error:
        raise ValueError(f"cannot read parser method {method_name}") from error
    unified = False
    ends: set[str] = set()
    callees: list[str] = []
    for node in ast.walk(tree):
        attr = _self_call_name(node)
        if attr == "_consume_end_tag":
            unified = True
        elif attr is not None and attr.startswith("_parse_") and attr not in _SKIP_METHODS:
            callees.append(attr)
        elif isinstance(node, ast.Compare):
            ends.update(_end_keywords(node))
    return unified, ends, callees


def _self_call_name(node: ast.AST) -> str | None:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    value = node.func.value
    if isinstance(value, ast.Name) and value.id == "self":
        return node.func.attr
    return None


def _end_keywords(node: ast.Compare) -> set[str]:
    found: set[str] = set()
    pieces = [node.left, *node.comparators]
    for piece in pieces:
        for value in _string_constants(piece):
            if _END_KEYWORD.fullmatch(value):
                found.add(value)
    return found


def _string_constants(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, (ast.List, ast.Set, ast.Tuple)):
        values: list[str] = []
        for elt in node.elts:
            values.extend(_string_constants(elt))
        return values
    return []


def _prompt_lines(document: SyntaxDocument, digest: str) -> list[str]:
    include = _trap(document, kind="shape", name="include", shape="keyword_arguments")
    namespace = _trap(document, kind="keyword", name="namespace", shape=None)
    lines = [
        f"Kida syntax cheat sheet. Dialect {document['dialect_id']}.",
        f"Digest: {digest} (sha256 of canonical kida.syntax/1).",
        "Full manifest: kida syntax --json.",
        "Component import and call strings: kida components <root> --json.",
        "A later Bangle file format reuses this manifest to say which Kida syntax is valid.",
        "",
        "Traps:",
        (
            '- {% include "x.html", a=b %} is not valid '
            f"({include['code']}: {include['message']}). "
            'Use {% from "x.html" import name %} and {{ name(...) }}. '
            "kida components <root> --json has the exact import and call strings. "
            "The parser cannot know the {% def %} name."
        ),
        _closer_line(document["statements"]),
        f"- {namespace['message']}",
    ]
    shown = {("shape", "include", "keyword_arguments"), ("keyword", "namespace", None)}
    for trap in document["traps"]:
        key = (trap["kind"], trap["name"], trap["shape"])
        if key in shown:
            continue
        lines.append(f"- {trap['message']}")
    lines.append("")
    lines.append("Statements:")
    lines.extend(_statement_line(statement) for statement in document["statements"])
    lines.append("")
    lines.extend(_packed_names("Filters:", [item["name"] for item in document["filters"]]))
    lines.extend(_packed_names("Tests:", [item["name"] for item in document["tests"]]))
    lines.extend(_packed_names("Globals:", [item["name"] for item in document["globals"]]))
    return lines


def _trap(
    document: SyntaxDocument,
    *,
    kind: Literal["keyword", "shape"],
    name: str,
    shape: str | None,
) -> TrapEntry:
    for trap in document["traps"]:
        if trap["kind"] == kind and trap["name"] == name and trap["shape"] == shape:
            return trap
    raise ValueError(f"syntax manifest is missing the {kind} trap {name!r} shape={shape!r}")


def _closer_line(statements: list[StatementEntry]) -> str:
    special = [item for item in statements if item["closer"] not in (None, "{% end %}")]
    base = "- Closers are {% end %}, not {% endif %} or {% endmacro %}."
    if not special:
        return base
    details = "; ".join(f"{{% {item['name']} %}} closes with {item['closer']}" for item in special)
    return f"{base[:-1]}. {details}."


def _statement_line(statement: StatementEntry) -> str:
    closer = statement["closer"]
    note = ""
    if closer is None:
        note = " (no closer)"
    elif closer not in statement["arguments"]:
        note = f" (closer {closer})"
    return f"  {statement['name']}: {statement['arguments']}{note}"


def _packed_names(label: str, names: list[str], width: int = 96) -> list[str]:
    lines: list[str] = []
    current = label
    for name in names:
        candidate = f"{current} {name}" if current == label else f"{current}, {name}"
        if len(candidate) <= width or current == label:
            current = candidate
            continue
        lines.append(current)
        current = f"  {name}"
    lines.append(current)
    return lines
