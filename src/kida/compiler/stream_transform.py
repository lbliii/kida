"""Block render-mode planning and sync-to-stream Python AST transformation.

Transforms compiled sync block stmts (_append calls) into streaming stmts
(yield expressions). This eliminates a redundant full Kida AST compilation
per block by deriving the stream variant from the sync compilation output.

The immutable plan selects direct compilation or transformation for each
streaming variant. The transform replaces:
    _append(expr)  →  yield expr
    return ''.join(buf)  →  (removed)

Nested functions are left untouched. Call-slot callbacks and other nested
callables append into their own buffer and return a string. Rewriting those
``_append`` calls into ``yield`` makes the callback a generator, which the
component then fails to join.

The transformed block builders preserve preamble/cache ordering and append the
return/generator sentinel required by the runtime dispatch contract.

Uses copy-on-write: only nodes on the path to ``_append`` call sites are
copied.  Unchanged subtrees are shared with the original AST, making this
safe to call multiple times on the same input (e.g. for stream + async
stream variants).
"""

from __future__ import annotations

import ast
import copy
from dataclasses import dataclass
from enum import Enum, auto
from typing import Any, final


@final
class BlockLoweringStrategy(Enum):
    """How one streaming block variant is produced."""

    COMPILE_DIRECT = auto()
    TRANSFORM_SYNC = auto()


@final
@dataclass(frozen=True, slots=True)
class BlockRenderModePlan:
    """Lowering strategies for the stream and async-stream block variants."""

    stream: BlockLoweringStrategy
    async_stream: BlockLoweringStrategy


@final
@dataclass(frozen=True, slots=True)
class BlockFunctionVariants:
    """The sync, stream, and async-stream functions lowered for one block."""

    sync: ast.FunctionDef
    stream: ast.FunctionDef
    async_stream: ast.AsyncFunctionDef


def plan_block_render_modes(
    *,
    is_region: bool,
    rebinds_append: bool,
    template_has_regions: bool,
    template_has_async: bool,
    nested_dispatch: bool = False,
) -> BlockRenderModePlan:
    """Choose direct compilation or sync-AST transformation for each variant."""
    direct_stream = is_region or rebinds_append or template_has_regions or nested_dispatch
    direct_async_stream = direct_stream or template_has_async
    return BlockRenderModePlan(
        stream=(
            BlockLoweringStrategy.COMPILE_DIRECT
            if direct_stream
            else BlockLoweringStrategy.TRANSFORM_SYNC
        ),
        async_stream=(
            BlockLoweringStrategy.COMPILE_DIRECT
            if direct_async_stream
            else BlockLoweringStrategy.TRANSFORM_SYNC
        ),
    )


def sync_body_to_stream(stmts: list[ast.stmt]) -> list[ast.stmt]:
    """Transform compiled sync body statements into streaming equivalents.

    Walks the AST and replaces ``_append(expr)`` calls with ``yield expr``.
    Uses copy-on-write so the original *stmts* are never modified — safe to
    call repeatedly on the same input.

    Args:
        stmts: Compiled Python AST statements from sync block compilation.

    Returns:
        New list of statements with _append replaced by yield.
    """
    transformer = _AppendToYield()
    result: list[ast.stmt] = []
    for stmt in stmts:
        new_stmt = transformer.visit(stmt)
        if new_stmt is not None:
            result.append(new_stmt)
    return result


def _build_transformed_block_body(
    *,
    preamble: list[ast.stmt],
    cache_assignments: list[ast.stmt],
    compiled_stmts: list[ast.stmt],
) -> list[ast.stmt]:
    """Assemble one transformed block body in runtime contract order."""
    return [
        *preamble,
        *cache_assignments,
        *sync_body_to_stream(compiled_stmts),
        ast.Return(value=None),
        ast.Expr(value=ast.Yield(value=None)),
    ]


def _block_arguments() -> ast.arguments:
    """Build the shared ``(ctx, _blocks)`` block function signature."""
    return ast.arguments(
        posonlyargs=[],
        args=[ast.arg(arg="ctx"), ast.arg(arg="_blocks")],
        vararg=None,
        kwonlyargs=[],
        kw_defaults=[],
        kwarg=None,
        defaults=[],
    )


def build_stream_block_function(
    name: str,
    *,
    preamble: list[ast.stmt],
    cache_assignments: list[ast.stmt],
    compiled_stmts: list[ast.stmt],
) -> ast.FunctionDef:
    """Build a sync generator block from compiled StringBuilder statements."""
    return ast.FunctionDef(
        name=f"_block_{name}_stream",
        args=_block_arguments(),
        body=_build_transformed_block_body(
            preamble=preamble,
            cache_assignments=cache_assignments,
            compiled_stmts=compiled_stmts,
        ),
        decorator_list=[],
        returns=None,
    )


def build_async_stream_block_function(
    name: str,
    *,
    preamble: list[ast.stmt],
    cache_assignments: list[ast.stmt],
    compiled_stmts: list[ast.stmt],
) -> ast.AsyncFunctionDef:
    """Build an async generator block from compiled StringBuilder statements."""
    return ast.AsyncFunctionDef(
        name=f"_block_{name}_stream_async",
        args=_block_arguments(),
        body=_build_transformed_block_body(
            preamble=preamble,
            cache_assignments=cache_assignments,
            compiled_stmts=compiled_stmts,
        ),
        decorator_list=[],
        returns=None,
    )


class _AppendToYield(ast.NodeTransformer):
    """Replace ``_append(expr)`` with ``yield expr`` in Python AST.

    Overrides ``generic_visit`` with a copy-on-write strategy: only nodes
    whose children actually changed are shallow-copied.  Unchanged subtrees
    are returned as-is (identity), so the original AST is never mutated.
    """

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        """Keep nested callables as string-building scopes."""
        return node

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AsyncFunctionDef:
        """Keep nested async callables out of the sync-to-stream rewrite."""
        return node

    def visit_Expr(self, node: ast.Expr) -> ast.Expr:
        """Transform _append(x) expression statements to yield x."""
        # Match: _append(expr) — the standard output pattern
        if (
            isinstance(node.value, ast.Call)
            and isinstance(node.value.func, ast.Name)
            and node.value.func.id == "_append"
            and len(node.value.args) == 1
        ):
            return ast.copy_location(
                ast.Expr(value=ast.Yield(value=node.value.args[0])),
                node,
            )
        # Not an _append call — return as-is (no mutation)
        return node

    def generic_visit(self, node: ast.AST) -> ast.AST:
        """Copy-on-write: only copy nodes whose children changed."""
        changes: dict[str, Any] = {}

        for field, old_value in ast.iter_fields(node):
            if isinstance(old_value, list):
                new_values: list[Any] = []
                changed = False
                for item in old_value:
                    if isinstance(item, ast.AST):
                        new_item = self.visit(item)
                        if new_item is not item:
                            changed = True
                        if isinstance(new_item, list):
                            new_values.extend(new_item)
                        elif new_item is not None:
                            new_values.append(new_item)
                        else:
                            changed = True  # node removed
                    else:
                        new_values.append(item)
                if changed:
                    changes[field] = new_values
            elif isinstance(old_value, ast.AST):
                new_value = self.visit(old_value)
                if new_value is not old_value:
                    changes[field] = new_value

        if not changes:
            return node  # No modifications — return same node (identity)

        # Shallow copy and apply only the changed fields
        new_node = copy.copy(node)
        for field, value in changes.items():
            setattr(new_node, field, value)
        return new_node
