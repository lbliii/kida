"""Shared K-WARN-003 analysis for child blocks the parent chain does not define.

Compile-time warnings and ``kida check`` both call this module so a block that
is rendered by name, or suppressed with ``{# kida: noqa: K-WARN-003 #}``, is
treated the same way on every surface.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import TYPE_CHECKING, Any

from kida.exceptions import ErrorCode, TemplateError, TemplateNotFoundError, TemplateWarning
from kida.nodes import Block, Const, Extends

if TYPE_CHECKING:
    from kida.nodes import Template as TemplateNode

DEAD_OVERRIDE_NOQA = re.compile(r"kida:\s*noqa:\s*K-WARN-003", re.IGNORECASE)
_COMMENT_RE = re.compile(r"\{#.*?#\}", re.DOTALL)


def normalize_rendered_blocks(value: object) -> frozenset[str]:
    """Return a frozenset of rendered block names, or raise TypeError."""
    if value is None:
        return frozenset()
    if isinstance(value, str) or not isinstance(value, Iterable):
        raise TypeError("rendered_blocks must be an iterable of block names")
    return frozenset(_require_block_name(item) for item in value)


def require_rendered_block_name(name: object) -> str:
    """Return *name* when it is a non-empty block name."""
    return _require_block_name(name)


def _require_block_name(name: object) -> str:
    if not isinstance(name, str) or not name:
        raise TypeError("rendered block names must be non-empty strings")
    return name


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


def dead_override_is_suppressed(source: str | None, lineno: int | None) -> bool:
    """Return True when a noqa pragma sits on or immediately before the block."""
    for line in (_source_line(source, lineno), _previous_source_line(source, lineno)):
        for comment in _COMMENT_RE.findall(line):
            if DEAD_OVERRIDE_NOQA.search(comment):
                return True
    return False


def collect_dead_override_warnings(
    ast: TemplateNode,
    *,
    name: str | None,
    source: str | None,
    parent_name: str,
    parent_filename: str | None,
    parent_blocks: set[str],
    rendered_blocks: frozenset[str],
) -> list[TemplateWarning]:
    """Return K-WARN-003 findings for child blocks the parent chain does not define."""
    body = getattr(ast, "body", ())
    own = [node for node in body if isinstance(node, Block)]
    where = f"'{parent_name}'"
    if parent_filename:
        where += f" ({parent_filename})"
    available = ", ".join(sorted(parent_blocks)) or "none"
    warnings: list[TemplateWarning] = []
    for block in own:
        if block.name in parent_blocks or block.name in rendered_blocks:
            continue
        if dead_override_is_suppressed(source, block.lineno):
            continue
        warnings.append(
            TemplateWarning(
                code=ErrorCode.BLOCK_NOT_IN_PARENT,
                message=(
                    f"Block '{block.name}' does not override anything in the parent chain: "
                    f"parent {where} has no block with that name, so it only renders via "
                    f"render_block() by name. Parent blocks: {available}. "
                    f"Register the name with Environment(rendered_blocks=...) or "
                    f"env.register_rendered_block('{block.name}'), or suppress with "
                    f"{{# kida: noqa: K-WARN-003 #}}."
                ),
                template_name=name,
                lineno=block.lineno,
                suggestion=(
                    f"If a framework renders this block by name, register it with "
                    f"Environment(rendered_blocks={{'{block.name}'}}) or "
                    f"env.register_rendered_block('{block.name}'). Otherwise rename the "
                    f"block to match the parent, add it to the parent template, or suppress "
                    f"with {{# kida: noqa: K-WARN-003 #}}."
                ),
            )
        )
    return warnings


def analyze_dead_overrides(
    environment: Any,
    ast: TemplateNode,
    name: str | None,
    source: str | None,
) -> list[TemplateWarning]:
    """Load the parent chain and return shared K-WARN-003 findings.

    Only a literal ``{% extends "x" %}`` is checked, and only when the parent
    loads. Blocks defined anywhere up the inheritance chain count. Names in
    ``environment.rendered_blocks`` and blocks marked with
    ``{# kida: noqa: K-WARN-003 #}`` are omitted.
    """
    body = getattr(ast, "body", ())
    extends = next((node for node in body if isinstance(node, Extends)), None)
    if extends is None or not isinstance(extends.template, Const):
        return []
    if not isinstance(extends.template.value, str):
        return []
    own = [node for node in body if isinstance(node, Block)]
    if not own:
        return []
    parent_name = extends.template.value
    collecting = environment._collecting_imports
    if parent_name == name or parent_name in collecting:
        return []
    if name is not None:
        collecting.add(name)
    try:
        try:
            parent = environment.get_template(parent_name)
            parent_blocks = environment._inherited_block_names(parent_name, name)
        except TemplateError, TemplateNotFoundError:
            return []
    finally:
        if name is not None:
            collecting.discard(name)
    if parent_blocks is None:
        return []
    rendered = getattr(environment, "rendered_blocks", None) or frozenset()
    if not isinstance(rendered, frozenset):
        rendered = normalize_rendered_blocks(rendered)
    return collect_dead_override_warnings(
        ast,
        name=name,
        source=source,
        parent_name=parent_name,
        parent_filename=parent.filename,
        parent_blocks=parent_blocks,
        rendered_blocks=rendered,
    )
