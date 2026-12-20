"""Template error enhancement — convert generic exceptions to TemplateRuntimeError.

Pure function: no Template state, no side effects.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kida.exceptions import TemplateRuntimeError
    from kida.render_context import RenderContext


def _is_macro_iteration_error(error_str: str) -> bool:
    """Return True only for iteration-specific MacroWrapper failures."""
    error_lower = error_str.lower()
    if "cannot iterate over macro" in error_lower:
        return True
    return "macrowrapper" in error_str and (
        "iterate" in error_lower or "iterable" in error_lower or "reversible" in error_lower
    )


_DEF_CALL_ERROR = re.compile(
    r"_def_(?P<name>\w+)\(\) (?:"
    r"missing \d+ required (?:positional|keyword-only) arguments?: (?P<missing>.+)"
    r"|got an unexpected keyword argument '(?P<unexpected>\w+)'"
    r"|takes (?P<takes>.+) but (?P<given>.+) (?:was|were) given)"
)


def _component_call_problem(error_str: str) -> tuple[str, str, str] | None:
    """Describe a failed {% def %} call in template terms.

    Python's own message names the compiled wrapper (_globals_setup.<locals>._def_card()).
    Returns (component name, plain-language problem, suggestion) or None when the
    error is not a def-call binding failure.
    """
    match = _DEF_CALL_ERROR.search(error_str)
    if match is None:
        return None
    name = match.group("name")
    if match.group("missing"):
        props = re.findall(r"'(\w+)'", match.group("missing"))
        listed = ", ".join(f"'{p}'" for p in props)
        noun = "prop" if len(props) == 1 else "props"
        return (
            name,
            f"missing required {noun} {listed}",
            f"Pass {', '.join(p + '=...' for p in props)} at the call site, or give "
            f"{'it' if len(props) == 1 else 'them'} a default in {{% def {name}(...) %}}.",
        )
    if match.group("unexpected"):
        prop = match.group("unexpected")
        return (
            name,
            f"unknown prop '{prop}'",
            f"Remove '{prop}' from the call, or add it to the parameters of {{% def {name}(...) %}}.",
        )
    return (
        name,
        f"too many positional arguments ({match.group('given')} given, it takes {match.group('takes')})",
        f"Pass extra values by name, or add parameters to {{% def {name}(...) %}}.",
    )


def enhance_template_error(
    error: Exception,
    render_ctx: RenderContext,
    source: str | None,
) -> TemplateRuntimeError:
    """Enhance a generic exception with template context from RenderContext.

    Converts generic Python exceptions into TemplateRuntimeError with
    template name, line number, and source snippet context.
    """
    from kida.exceptions import (
        ErrorCode,
        NoneComparisonError,
        TemplateRuntimeError,
        build_source_snippet,
    )
    from kida.render_context import RenderContext, get_render_context

    # Native exceptions must reach {% fallback %} unchanged. By the time an
    # uncaught one reaches the render boundary, the active context has already
    # unwound. Generated functions keep their own _rc for line tracking.
    tb = error.__traceback__
    while tb is not None:
        frame = tb.tb_frame
        if frame.f_globals.get("_get_render_ctx") is get_render_context:
            origin = frame.f_locals.get("_rc")
            if isinstance(origin, RenderContext):
                render_ctx = origin
                source = origin.source
        tb = tb.tb_next

    template_name = render_ctx.template_name
    lineno = render_ctx.line
    error_str = str(error).strip()
    error_type = type(error).__name__

    # Handle empty or ambiguous error messages (e.g., KeyError(1) yields "1")
    if not error_str:
        if hasattr(error, "args") and error.args:
            non_empty = [str(a) for a in error.args if str(a).strip()]
            if non_empty:
                error_str = f"{error_type}: {', '.join(non_empty)}"
            else:
                error_str = f"{error_type} (no details available)"
        else:
            error_str = f"{error_type} (no details available)"
    elif not error_str.startswith(error_type):
        error_str = f"{error_type}: {error_str}"

    # Build source snippet from template source
    snippet = None
    if source and lineno:
        snippet = build_source_snippet(source, lineno)

    # Handle None comparison errors specially
    if isinstance(error, TypeError) and "NoneType" in error_str:
        return NoneComparisonError(
            None,
            None,
            template_name=template_name,
            lineno=lineno,
            expression="<see stack trace>",
            source_snippet=snippet,
        )

    # Determine error code from exception type
    error_code = ErrorCode.RUNTIME_ERROR
    if isinstance(error, KeyError):
        error_code = ErrorCode.KEY_ERROR
    elif isinstance(error, AttributeError):
        error_code = ErrorCode.ATTRIBUTE_ERROR
    elif isinstance(error, ZeroDivisionError):
        error_code = ErrorCode.ZERO_DIVISION
    elif isinstance(error, TypeError):
        if _is_macro_iteration_error(error_str):
            error_code = ErrorCode.MACRO_ITERATION
        else:
            error_code = ErrorCode.TYPE_ERROR

    # A {% def %} component called with the wrong props: name the component and the prop.
    if isinstance(error, TypeError):
        problem = _component_call_problem(error_str)
        if problem is not None:
            component, detail, how_to_fix = problem
            return TemplateRuntimeError(
                f"Component '{component}' called with invalid props: {detail}",
                template_name=template_name,
                lineno=lineno,
                source_snippet=snippet,
                template_stack=list(render_ctx.template_stack),
                component_stack=list(render_ctx.component_stack),
                suggestion=how_to_fix,
                code=ErrorCode.COMPONENT_CALL_SIGNATURE,
            )

    # TypeError from arithmetic (e.g. str // int) - YAML/config may pass strings
    suggestion = None
    if (
        isinstance(error, TypeError)
        and "'str'" in error_str
        and ("unsupported operand" in error_str or "must be str" in error_str)
    ):
        suggestion = (
            "Values from YAML/config may be strings. Use the `int` filter "
            "(e.g. `| int` or `| default(0) | int`) or ensure numeric types at the data source."
        )

    # MacroWrapper iteration — macro/context variable name collision
    if suggestion is None and isinstance(error, TypeError) and _is_macro_iteration_error(error_str):
        suggestion = (
            "A macro and a context variable share the same name. Rename the macro "
            "(e.g. render_route_tabs) so the variable is not shadowed."
        )

    # AttributeError/TypeError: '_Undefined' — attribute access on missing value
    if (isinstance(error, (AttributeError, TypeError))) and (
        "_undefined" in error_str.lower()
        and ("not callable" in error_str.lower() or "has no attribute" in error_str.lower())
    ):
        suggestion = (
            "Attribute access on a missing value. Use optional chaining (`?.`) "
            "or check with `is defined`."
        )

    # AttributeError on None/NoneType — same suggestion (e.g. from filters)
    if (
        suggestion is None
        and isinstance(error, AttributeError)
        and ("has no attribute" in error_str.lower() and "nonetype" in error_str.lower())
    ):
        suggestion = (
            "Attribute access on a missing value. Use optional chaining (`?.`) "
            "or check with `is defined`."
        )

    # KeyError — safe key access
    if isinstance(error, KeyError) and error.args:
        key = error.args[0]
        suggestion = f"Key {key!r} not found. Use `.get({key!r})` or `?[{key!r}]` for safe access."

    # ZeroDivisionError
    if isinstance(error, ZeroDivisionError):
        suggestion = "Division by zero. Guard with `{% if divisor %}` or use `| default(1)`."

    # ValueError from format filter — %-style string with {} expected
    if suggestion is None and isinstance(error, ValueError) and "format filter" in error_str:
        suggestion = (
            "The format filter uses str.format() with {} placeholders, not %. "
            'For numbers use `x | format_number(2)` or `{{ "{:.2f}" | format(x) }}`.'
        )

    # ValueError + pluralize — non-numeric input
    if suggestion is None and isinstance(error, ValueError) and "pluralize" in error_str:
        suggestion = "pluralize expects a number. Use `| int` or ensure numeric value."

    # ValueError + date filter — strftime format
    if (
        suggestion is None
        and isinstance(error, ValueError)
        and ("Invalid format" in error_str or "strftime" in error_str)
    ):
        suggestion = "date filter uses strftime format (e.g. %Y, %m, %d). See strftime directives."

    # ValueError + invalid literal — int/float conversion
    if suggestion is None and isinstance(error, ValueError) and "invalid literal" in error_str:
        suggestion = (
            "Conversion failed. Use `| int` or `| float` for numeric coercion, "
            "or ensure correct type at data source."
        )

    # TypeError + join or reverse — sequence expected
    if (
        suggestion is None
        and isinstance(error, TypeError)
        and (
            "reversible" in error_str
            or "join an iterable" in error_str
            or "object is not iterable" in error_str
        )
    ):
        suggestion = (
            "join expects a sequence. Use `items | join(', ')`. "
            "reverse expects an iterable. Use `list(value) | reverse` if needed."
        )

    return TemplateRuntimeError(
        error_str,
        template_name=template_name,
        lineno=lineno,
        source_snippet=snippet,
        template_stack=list(render_ctx.template_stack),
        component_stack=list(render_ctx.component_stack),
        suggestion=suggestion,
        code=error_code,
    )
