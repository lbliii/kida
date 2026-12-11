"""Type conversion filters for Kida templates."""

from __future__ import annotations

import json
import warnings
from pathlib import PurePath
from typing import Any

from kida.exceptions import CoercionWarning, TemplateRuntimeError
from kida.utils.html import Markup, html_escape


def _filter_string(value: Any) -> str:
    """Convert to string."""
    return str(value)


def _filter_int(value: Any, default: int = 0, strict: bool = False) -> int:
    """Convert to integer.

    Use for values from YAML/config that may arrive as strings (e.g. excerpt_words,
    per_page). Apply before arithmetic (//, /, %) to avoid TypeError.

    Args:
        value: Value to convert to integer.
        default: Default value to return if conversion fails (default: 0).
        strict: If True, raise TemplateRuntimeError on conversion failure
            instead of returning default (default: False).

    Returns:
        Integer value, or default if conversion fails and strict=False.

    Raises:
        TemplateRuntimeError: If strict=True and conversion fails.

    Examples:
            >>> _filter_int("42")
        42
            >>> _filter_int("not a number")
        0
            >>> _filter_int("not a number", strict=True)
        TemplateRuntimeError: Cannot convert str to int: 'not a number'

    """
    try:
        return int(value)
    except (ValueError, TypeError) as e:
        if strict:
            raise TemplateRuntimeError(
                f"Cannot convert {type(value).__name__} to int: {value!r}",
                suggestion="Use | default(0) | int for optional conversion, or ensure value is numeric",
            ) from e
        warnings.warn(
            f"Filter 'int' silently converted {type(value).__name__} {value!r} to {default}. "
            f"Use | int(strict=true) to raise, or | default({default}) | int to be explicit.",
            CoercionWarning,
            stacklevel=2,
        )
        return default


def _filter_float(value: Any, default: float = 0.0, strict: bool = False) -> float:
    """Convert value to float.

    Args:
        value: Value to convert to float.
        default: Default value to return if conversion fails (default: 0.0).
        strict: If True, raise TemplateRuntimeError on conversion failure
            instead of returning default (default: False).

    Returns:
        Float value, or default if conversion fails and strict=False.

    Raises:
        TemplateRuntimeError: If strict=True and conversion fails.

    Examples:
            >>> _filter_float("3.14")
        3.14
            >>> _filter_float("not a number")
        0.0
            >>> _filter_float("not a number", strict=True)
        TemplateRuntimeError: Cannot convert str to float: 'not a number'

    """
    try:
        return float(value)
    except (ValueError, TypeError) as e:
        if strict:
            raise TemplateRuntimeError(
                f"Cannot convert {type(value).__name__} to float: {value!r}",
                suggestion="Use | default(0.0) | float for optional conversion, or ensure value is numeric",
            ) from e
        warnings.warn(
            f"Filter 'float' silently converted {type(value).__name__} {value!r} to {default}. "
            f"Use | float(strict=true) to raise, or | default({default}) | float to be explicit.",
            CoercionWarning,
            stacklevel=2,
        )
        return default


def _filter_list(value: Any) -> list[Any]:
    """Convert to list."""
    return list(value)


def _filter_typeof(value: Any) -> str:
    """Return generic type name for a value (bool, int, float, path, list, dict, none, str)."""
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "float"
    if isinstance(value, PurePath):
        return "path"
    if isinstance(value, list):
        return "list"
    if isinstance(value, dict):
        return "dict"
    if value is None:
        return "none"
    if isinstance(value, str):
        return "str"
    return type(value).__name__


# Characters that can end a script block, open an HTML comment, start an entity,
# or end a single-quoted attribute. JSON parsers decode the escapes back.
_JSON_HTML_ESCAPES = {
    ord("<"): "\\u003c",
    ord(">"): "\\u003e",
    ord("&"): "\\u0026",
    ord("'"): "\\u0027",
}


def _filter_tojson(
    value: Any,
    indent: int | None = None,
    *,
    attr: bool = False,
) -> Markup:
    """Convert value to JSON string (marked safe to prevent escaping).

    The default output is safe inside script blocks and single-quoted HTML
    attributes: <, >, & and ' become \\u003c, \\u003e, \\u0026 and \\u0027, which
    JSON parsers decode back to the original characters (the same escaping as
    Jinja's htmlsafe_json_dumps). It still contains double quotes, so use
    attr=True inside double-quoted attributes.

    Args:
        value: Value to serialize as JSON.
        indent: JSON indentation level (None for compact).
        attr: If True, HTML-entity-encode the output for safe embedding in
            double-quoted HTML attributes. The browser decodes entities before
            JavaScript reads the attribute value.
    """
    raw = json.dumps(value, indent=indent, default=str)
    # attr mode: entity-encode for double-quoted HTML attributes.
    raw = html_escape(raw) if attr else raw.translate(_JSON_HTML_ESCAPES)
    return Markup(raw)
