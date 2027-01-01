"""Lint rules for repeated imports and unjustified ``with context`` imports.

This module is a pure AST pass. It loads no templates and has no Environment
dependency, so it is safe to run on every compile.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from kida.exceptions import ErrorCode, TemplateWarning
from kida.nodes.structure import FromImport, Import

if TYPE_CHECKING:
    from kida.nodes import Template as TemplateNode
    from kida.nodes.base import Node

WITH_CONTEXT_PRAGMA = re.compile(
    r"kida:\s*(?:allow\s+with\s+context|noqa:\s*K-WARN-005)",
    re.IGNORECASE,
)
_COMMENT_RE = re.compile(r"\{#.*?#\}", re.DOTALL)


def _literal_template_name(node: Import | FromImport) -> str | None:
    value = getattr(node.template, "value", None)
    if isinstance(value, str):
        return value
    return None


def _source_line(source: str | None, lineno: int | None) -> str:
    if source is None or lineno is None or lineno < 1:
        return ""
    lines = source.splitlines()
    if lineno > len(lines):
        return ""
    return lines[lineno - 1]


def _previous_source_line(source: str | None, lineno: int | None) -> str:
    if source is None or lineno is None or lineno < 2:
        return ""
    lines = source.splitlines()
    index = lineno - 2
    while index >= 0 and not lines[index].strip():
        index -= 1
    if index < 0:
        return ""
    return lines[index]


def with_context_is_justified(source: str | None, lineno: int | None) -> bool:
    """Return True when an inline pragma justifies a ``with context`` import."""
    for line in (_source_line(source, lineno), _previous_source_line(source, lineno)):
        for comment in _COMMENT_RE.findall(line):
            if WITH_CONTEXT_PRAGMA.search(comment):
                return True
    return False


def _iter_imports(node: Node) -> list[Import | FromImport]:
    found: list[Import | FromImport] = []
    stack = [node]
    while stack:
        current = stack.pop()
        if isinstance(current, (Import, FromImport)):
            found.append(current)
        stack.extend(current.iter_child_nodes())
    found.sort(key=lambda item: (item.lineno, item.col_offset))
    return found


def collect_import_lint_warnings(
    ast: TemplateNode,
    *,
    name: str | None,
    source: str | None,
) -> list[TemplateWarning]:
    """Return K-WARN-004 and K-WARN-005 findings for one template AST."""
    warnings: list[TemplateWarning] = []
    seen: dict[str, int] = {}
    for node in _iter_imports(ast):
        target = _literal_template_name(node)
        if target is None:
            continue
        first_line = seen.get(target)
        if first_line is None:
            seen[target] = node.lineno
        else:
            warnings.append(
                TemplateWarning(
                    code=ErrorCode.DUPLICATE_TEMPLATE_IMPORT,
                    message=(
                        f"Template '{target}' is imported more than once in this file "
                        f"(first at line {first_line}). Import it once and reuse the names."
                    ),
                    template_name=name,
                    lineno=node.lineno,
                    suggestion=(
                        "Combine the imports into one {% from %} / {% import %} statement, "
                        "or keep a single import at the top of the file."
                    ),
                )
            )
        if node.with_context and not with_context_is_justified(source, node.lineno):
            warnings.append(
                TemplateWarning(
                    code=ErrorCode.WITH_CONTEXT_IMPORT,
                    message=(
                        f"Import of '{target}' uses 'with context' without a justification. "
                        "Context-sharing imports re-execute on every render and skip the "
                        "per-render import cache."
                    ),
                    template_name=name,
                    lineno=node.lineno,
                    suggestion=(
                        "Drop 'with context' unless the imported macros need caller variables. "
                        "If they do, add {# kida: allow with context #} on the same or previous line."
                    ),
                )
            )
    return warnings
