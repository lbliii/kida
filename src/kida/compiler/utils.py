"""Typed compiler helpers shared without expanding mixin contracts."""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from kida.exceptions import ErrorCode, TemplateWarning

# Node types whose evaluation can raise at render time. Their generated code
# updates the render context before evaluation so diagnostics point at the
# originating template line.
LINE_TRACKED_NODE_TYPES: Final = frozenset(
    {
        "Output",
        "For",
        "AsyncFor",
        "If",
        "Match",
        "Set",
        "Let",
        "CallBlock",
        "Do",
        "WithConditional",
        "With",
        "Provide",
        "Include",
        "FromImport",
        "Import",
        "Embed",
    }
)

_BINOPS: dict[str, ast.operator] = {
    "+": ast.Add(),
    "-": ast.Sub(),
    "*": ast.Mult(),
    "/": ast.Div(),
    "//": ast.FloorDiv(),
    "%": ast.Mod(),
    "**": ast.Pow(),
}

_UNARYOPS: dict[str, ast.unaryop] = {
    "-": ast.USub(),
    "+": ast.UAdd(),
    "not": ast.Not(),
}

_CMPOPS: dict[str, ast.cmpop] = {
    "==": ast.Eq(),
    "!=": ast.NotEq(),
    "<": ast.Lt(),
    "<=": ast.LtE(),
    ">": ast.Gt(),
    ">=": ast.GtE(),
    "in": ast.In(),
    "not in": ast.NotIn(),
    "is": ast.Is(),
    "is not": ast.IsNot(),
}


# Node types that have no child fields and no location attributes (Load, Store,
# Add, Eq, ...). They can never need a location or pass one on, so the location
# pass skips them instead of pushing and popping them.
_LOCATION_LEAF_TYPES: Final = frozenset(
    cls
    for cls in vars(ast).values()
    if isinstance(cls, type)
    and issubclass(cls, ast.AST)
    and not cls._fields
    and not cls._attributes
)


def fix_missing_locations_fast[T: ast.AST](node: T) -> T:
    """Fill missing Python AST locations while preserving the concrete AST type.

    This mirrors :func:`ast.fix_missing_locations`: each child inherits the
    current parent location unless it already carries its own value. Kida emits
    large generated ASTs during compile, so the iterative traversal avoids
    recursive ``ast.iter_fields()`` overhead on the compile hot path.
    """
    ast_type = ast.AST
    leaf_types = _LOCATION_LEAF_TYPES
    isinst = isinstance
    stack: list[tuple[ast.AST, tuple[int, int, int, int]]] = [(node, (1, 0, 1, 0))]
    pop = stack.pop
    push = stack.append
    while stack:
        current, loc = pop()
        d = current.__dict__
        if current._attributes:
            if (
                "lineno" in d
                or "col_offset" in d
                or d.get("end_lineno") is not None
                or d.get("end_col_offset") is not None
            ):
                # Some location is already set: follow ast.fix_missing_locations.
                lineno, col_offset, end_lineno, end_col_offset = loc
                if "lineno" not in d:
                    d["lineno"] = lineno
                else:
                    lineno = d["lineno"]
                value = d.get("end_lineno")
                if value is None:
                    d["end_lineno"] = end_lineno
                else:
                    end_lineno = value
                if "col_offset" not in d:
                    d["col_offset"] = col_offset
                else:
                    col_offset = d["col_offset"]
                value = d.get("end_col_offset")
                if value is None:
                    d["end_col_offset"] = end_col_offset
                else:
                    end_col_offset = value
                loc = (lineno, col_offset, end_lineno, end_col_offset)
            else:
                # Common case: nothing set yet, inherit all four at once.
                d["lineno"], d["col_offset"], d["end_lineno"], d["end_col_offset"] = loc
        for field_name in current._fields:
            field = d.get(field_name)
            if field is None:
                continue
            field_type = type(field)
            if field_type is list:
                for item in field:
                    if isinst(item, ast_type) and type(item) not in leaf_types:
                        push((item, loc))
            elif field_type not in leaf_types and isinst(field, ast_type):
                push((field, loc))
    return node


def make_line_marker(lineno: int) -> ast.Assign:
    """Build ``_rc.line = lineno`` for render-time error attribution."""
    return ast.Assign(
        targets=[
            ast.Attribute(
                value=ast.Name(id="_rc", ctx=ast.Load()),
                attr="line",
                ctx=ast.Store(),
            )
        ],
        value=ast.Constant(value=lineno),
    )


def make_template_warning(
    code: ErrorCode,
    message: str,
    *,
    template_name: str | None,
    lineno: int | None = None,
    suggestion: str | None = None,
) -> TemplateWarning:
    """Build an immutable compiler warning with template provenance."""
    from kida.exceptions import TemplateWarning

    return TemplateWarning(
        code=code,
        message=message,
        template_name=template_name,
        lineno=lineno,
        suggestion=suggestion,
    )


def get_binop(op: str) -> ast.operator:
    """Map binary operator string to AST operator. Raises KeyError on unknown."""
    try:
        return _BINOPS[op]
    except KeyError:
        raise KeyError(f"unknown binary operator: {op!r}") from None


def get_unaryop(op: str) -> ast.unaryop:
    """Map unary operator string to AST operator. Raises KeyError on unknown."""
    try:
        return _UNARYOPS[op]
    except KeyError:
        raise KeyError(f"unknown unary operator: {op!r}") from None


def get_cmpop(op: str) -> ast.cmpop:
    """Map comparison operator string to AST operator. Raises KeyError on unknown."""
    try:
        return _CMPOPS[op]
    except KeyError:
        raise KeyError(f"unknown comparison operator: {op!r}") from None
