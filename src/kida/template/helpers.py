"""Pure runtime helper functions injected into the template namespace.

These functions are called by compiled template code at render time.
None of them close over Environment state — they are pure functions
that use only their parameters and deferred imports.

Thread-Safety:
All functions are stateless and safe for concurrent use.

"""

from __future__ import annotations

import weakref
from collections.abc import Mapping
from time import perf_counter as _perf_counter
from typing import TYPE_CHECKING, Any, Never, cast

from kida.exceptions import UndefinedError
from kida.render_accumulator import RenderAccumulator
from kida.render_accumulator import get_accumulator as _get_accumulator
from kida.render_capture import get_capture as _get_capture
from kida.utils.html import Markup
from kida.utils.html import spaceless as _html_spaceless

if TYPE_CHECKING:
    from collections.abc import Callable

# =============================================================================
# Undefined Sentinel
# =============================================================================
# Returned by _safe_getattr when attribute access fails. Distinguished from
# real values by is_defined() so that ``x.missing_attr is defined`` is False.
# Stringifies as "" and is falsy — matching Kida's existing behavior for
# missing attributes in template output.
#
# Thread-Safety: Singleton, immutable, no mutable state.
# =============================================================================


class _Undefined:
    """Sentinel for failed attribute access on objects.

    Import the class as ``Undefined``. The class object keeps the name
    ``_Undefined`` so exception text that includes the type name stays stable.

    - ``str(_Undefined())`` returns ``""`` (template output unchanged)
    - ``bool(_Undefined())`` returns ``False`` (falsy guard works)
    - ``is_defined()`` recognises it as "not defined"
    """

    __slots__ = ()

    def __str__(self) -> str:
        return ""

    def __repr__(self) -> str:
        return "Undefined"

    def __bool__(self) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return isinstance(other, _Undefined)

    def __hash__(self) -> int:
        return hash(type(self))

    def __iter__(self):
        """Empty iterator so ``{% for x in missing %}`` silently yields nothing."""
        return iter(())

    def __len__(self) -> int:
        return 0

    _no_default = object()

    def get(self, key: str, default: object | None = _no_default) -> object:
        """Return default for any key; enables obj.missing.get('x', 'fb') pattern.

        If ``default`` is provided, return it unchanged (including an explicit
        ``None``). If ``default`` is omitted, return ``UNDEFINED`` so Kida can
        distinguish an omitted default from an explicit ``None``.
        """
        if default is _Undefined._no_default:
            return UNDEFINED
        return default

    def keys(self) -> list[str]:
        """Empty keys; enables {% for k in missing.keys() %} without error."""
        return []

    def values(self) -> list[object]:
        """Empty values; enables {% for v in missing.values() %} without error."""
        return []

    def items(self) -> list[tuple[str, object]]:
        """Empty items; enables {% for k, v in missing.items() %} without error."""
        return []


UNDEFINED = _Undefined()

# Public alias for cross-package ``isinstance`` checks. Same class object.
Undefined = _Undefined

# Sentinel for dict.get() miss detection — avoids KeyError allocation on miss.
# ``MISSING`` is the same object. Lookup treats ``value is MISSING`` as absence,
# so the object identity is the protocol.
_MISS = object()
MISSING = _MISS


def safe_getattr(obj: object, name: str) -> object:
    """Get attribute with dict fallback and None-safe handling.

    Resolution order:
    - Dicts and other Mappings: subscript first (user data), getattr
      fallback (methods). This prevents dict method names like
      ``items``, ``keys``, ``values``, ``get`` from shadowing user data keys.
    - Objects: getattr first, subscript fallback.

    None Handling (like Hugo/Go templates):
    - If obj is None, returns UNDEFINED (prevents crashes)
    - If attribute value is None, returns "" (normalizes output)

    Not-Found Handling:
    - Returns the ``UNDEFINED`` sentinel when the attribute/key is
      not found.  ``UNDEFINED`` stringifies as ``""`` (so template
      output is unchanged) but ``is_defined()`` recognises it as
      *not defined*, fixing ``x.missing is defined`` → False.

    Complexity: O(1)
    """
    if obj is None:
        return UNDEFINED
    # Fast path: plain dicts (the common case — template ctx is always dict).
    # type() is dict skips the isinstance MRO probe; dict subclasses fall
    # through to the isinstance branch which preserves subscript-first order.
    if type(obj) is dict:
        val = dict.get(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        # Fallback to getattr for dict methods (items, keys, etc.)
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        return UNDEFINED
    if isinstance(obj, dict):
        try:
            val = obj[name]  # ty: ignore[invalid-argument-type]
            return "" if val is None else val
        except KeyError:
            try:
                val = getattr(obj, name)
                return "" if val is None else val
            except AttributeError:
                return UNDEFINED
    if isinstance(obj, Mapping):
        # Non-dict mappings (UserDict, ChainMap, MappingProxyType, ...) follow
        # the same key-first order as dicts, so keys named `items`, `keys`,
        # `values` or `get` return the data, not the method.
        try:
            val = obj[name]  # ty: ignore[invalid-argument-type]
        except KeyError:
            pass
        else:
            return "" if val is None else val
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        return UNDEFINED
    val = getattr(obj, name, _MISS)
    if val is not _MISS:
        return "" if val is None else val
    try:
        val = obj[name]  # ty: ignore[not-subscriptable]
        return "" if val is None else val
    except KeyError, TypeError:
        return UNDEFINED


def getattr_preserve_none(obj: object, name: str) -> object:
    """Get attribute with mapping fallback, preserving None values.

    Like safe_getattr but preserves None values instead of converting
    to empty string. Used for optional chaining (?.) so that null
    coalescing (??) can work correctly.

    Resolution order matches safe_getattr: Mappings try subscript first.

    Complexity: O(1)
    """
    if type(obj) is dict:
        val = dict.get(obj, name, _MISS)
        if val is not _MISS:
            return val
        # Fallback to getattr for dict methods (items, keys, etc.)
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return val
        return None
    if isinstance(obj, Mapping):
        try:
            return obj[name]  # ty: ignore[invalid-argument-type]
        except KeyError:
            try:
                return getattr(obj, name)
            except AttributeError:
                return None
    val = getattr(obj, name, _MISS)
    if val is not _MISS:
        return val
    try:
        return obj[name]  # ty: ignore[not-subscriptable]
    except KeyError, TypeError:
        return None


def getitem_preserve_none(obj: object, key: object) -> object:
    """Optional subscript with Mapping fallback, preserving None values.

    Used by `?[key]` in lenient mode. Mapping receivers return ``None`` for
    missing keys (mirroring ``dict.get(key)``); other subscriptable receivers
    return ``None`` on ``KeyError``/``IndexError``/``TypeError``.

    Complexity: O(1)
    """
    if isinstance(obj, Mapping):
        mapping = cast("Mapping[Any, Any]", obj)
        return mapping.get(key)
    try:
        return cast("Any", obj)[key]
    except KeyError, IndexError, TypeError:
        return None


# =============================================================================
# Strict Attribute Access (the default; Environment(strict_undefined=False) opts out)
# =============================================================================
# These variants raise UndefinedError on missing attributes instead of
# returning UNDEFINED/"". Used when the user wants to catch template typos.


def _raise_undefined_attr(obj: object, name: str, *, preserve_none: bool = False) -> Never:
    """Raise UndefinedError for missing attribute/key access."""
    from kida.exceptions import build_source_snippet
    from kida.render_context import get_render_context

    render_ctx = get_render_context()
    template_name = render_ctx.template_name if render_ctx else None
    lineno = render_ctx.line if render_ctx else None
    source = render_ctx.source if render_ctx else None
    snippet = build_source_snippet(source, lineno) if source and lineno else None
    template_stack = list(render_ctx.template_stack) if render_ctx else []
    component_stack = list(render_ctx.component_stack) if render_ctx else []
    declared = render_ctx.declared_definitions if render_ctx else None

    obj_type = type(obj).__name__
    qual_name = name if obj is None else f"{obj_type}.{name}"
    if type(obj) is str and obj == "":
        # An attribute whose value is None reads back as "" (see strict_getattr), so
        # a chain through it ends here. Say so instead of blaming the str type.
        qual_name = f"(None or empty value).{name}"
    if isinstance(obj, Mapping):
        available_names = frozenset(f"{obj_type}.{key}" for key in obj if isinstance(key, str))
    elif obj is None or (type(obj) is str and obj == ""):
        available_names = frozenset()
    else:
        available_names = frozenset(
            f"{obj_type}.{attr}" for attr in dir(obj) if not attr.startswith("_")
        )

    raise UndefinedError(
        qual_name,
        template_name,
        lineno,
        available_names=available_names,
        source_snippet=snippet,
        template_stack=template_stack,
        component_stack=component_stack,
        kind="attribute/key",
        declared_definitions=declared,
    ) from None


def strict_getattr(obj: object, name: str) -> object:
    """Like safe_getattr but raises UndefinedError on missing attributes.

    Used when Environment(strict_undefined=True), the default, to catch typos in
    attribute access at render time.
    """
    if obj is None:
        _raise_undefined_attr(obj, name)
    if type(obj) is dict:
        val = dict.get(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        _raise_undefined_attr(obj, name)
    if isinstance(obj, dict):
        try:
            val = obj[name]  # ty: ignore[invalid-argument-type]
            return "" if val is None else val
        except KeyError:
            try:
                val = getattr(obj, name)
                return "" if val is None else val
            except AttributeError:
                _raise_undefined_attr(obj, name)
    if isinstance(obj, Mapping):
        # Same key-first order as dicts (see safe_getattr).
        try:
            val = obj[name]  # ty: ignore[invalid-argument-type]
        except KeyError:
            pass
        else:
            return "" if val is None else val
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return "" if val is None else val
        _raise_undefined_attr(obj, name)
    val = getattr(obj, name, _MISS)
    if val is not _MISS:
        return "" if val is None else val
    try:
        val = obj[name]  # ty: ignore[not-subscriptable]
        return "" if val is None else val
    except KeyError, TypeError:
        _raise_undefined_attr(obj, name)
    return UNDEFINED  # unreachable, satisfies type checker


def strict_getattr_preserve_none(obj: object, name: str) -> object:
    """Like getattr_preserve_none but raises UndefinedError on missing object attrs.

    Semantics (v0.8.0+):

    - Mapping receivers (``dict`` and ``collections.abc.Mapping`` subclasses):
      missing keys short-circuit to ``None``, mirroring ``dict.get(key)``.
      Used by ``?.`` on config/JSON/kwargs-style data where the schema is open.
    - Object receivers (non-Mapping): missing attributes still raise
      ``UndefinedError`` to catch template typos against an object's schema.
    """
    if type(obj) is dict:
        val = dict.get(obj, name, _MISS)
        if val is not _MISS:
            return val
        val = getattr(obj, name, _MISS)
        if val is not _MISS:
            return val
        return None
    if isinstance(obj, Mapping):
        try:
            return obj[name]  # ty: ignore[invalid-argument-type]
        except KeyError:
            try:
                return getattr(obj, name)
            except AttributeError:
                return None
    val = getattr(obj, name, _MISS)
    if val is not _MISS:
        return val
    try:
        return obj[name]  # ty: ignore[not-subscriptable]
    except KeyError, TypeError:
        _raise_undefined_attr(obj, name, preserve_none=True)
    return None  # unreachable, satisfies type checker


def strict_getitem_preserve_none(obj: object, key: object) -> object:
    """Like getitem_preserve_none but strict on non-Mapping subscript misses.

    Semantics (v0.8.0+):

    - Mapping receivers: missing keys short-circuit to ``None``.
    - Sequence / other subscriptable receivers: out-of-range or invalid-key
      access raises ``UndefinedError``. Off-by-one on a list is almost always
      a bug, so strict mode preserves typo detection there.
    """
    if isinstance(obj, Mapping):
        mapping = cast("Mapping[Any, Any]", obj)
        return mapping.get(key)
    try:
        return cast("Any", obj)[key]
    except KeyError, IndexError, TypeError:
        _raise_undefined_attr(obj, str(key), preserve_none=True)
    return None  # unreachable, satisfies type checker


# =============================================================================
# Shared Base Namespace (Performance Optimization)
# =============================================================================
# Static entries shared across all Template instances to avoid repeated
# dictionary construction. These are copied once per Template.__init__
# instead of constructed fresh each time.
#
# Thread-Safety: This dict is read-only after module load.
# =============================================================================

# Sentinel for region param defaults that reference ctx (evaluated at call time, not def time)
_REGION_DEFAULT = object()


def markup_concat(left: object, right: object) -> str:
    """Concatenate for ~ operator, preserving Markup safety.

    If either operand is Markup, the result is Markup and the non-Markup
    operand is HTML-escaped via Markup.__add__/__radd__. If neither is
    Markup, both are converted to plain strings.
    """
    left = left if isinstance(left, Markup) else str(left)
    right = right if isinstance(right, Markup) else str(right)
    return left + right


STATIC_NAMESPACE: dict[str, Any] = {
    "__builtins__": {"__import__": __import__},
    "_Markup": Markup,
    "_REGION_DEFAULT": _REGION_DEFAULT,
    "_str": str,
    "_len": len,
    "_range": range,
    "_list": list,
    "_dict": dict,
    "_set": set,
    "_tuple": tuple,
    "_isinstance": isinstance,
    "_bool": bool,
    "_int": int,
    "_float": float,
    "_get_accumulator": _get_accumulator,
    "_get_capture": _get_capture,
    "_perf_counter": _perf_counter,
    "_UNDEFINED": UNDEFINED,
    "_markup_concat": markup_concat,
}


def record_filter_usage[T](acc: RenderAccumulator | None, name: str, result: T) -> T:
    """Record filter usage for profiling, returning the result unchanged.

    Called by compiled code for every filter invocation. When profiling
    is disabled (acc is None), the cost is a single falsy check + return.

    Args:
        acc: RenderAccumulator instance, or None when profiling is off
        name: Filter name for recording
        result: The filter's return value (passed through unchanged)

    Returns:
        The result argument unchanged.
    """
    if acc is not None:
        acc.record_filter(name)
    return result


def record_macro_usage[T](acc: RenderAccumulator | None, name: str, result: T) -> T:
    """Record macro ({% def %}) call for profiling, returning the result unchanged.

    Called by compiled code for every macro invocation. When profiling
    is disabled (acc is None), the cost is a single falsy check + return.

    Args:
        acc: RenderAccumulator instance, or None when profiling is off
        name: Macro/def name for recording
        result: The macro's return value (passed through unchanged)

    Returns:
        The result argument unchanged.
    """
    if acc is not None:
        acc.record_macro(name)
    return result


class ContextDict(dict[str, Any]):
    """Render context mapping that can be weakly referenced.

    Built-in ``dict`` rejects ``weakref.ref``. Defs capture this subclass so
    the context and compiled callable can reclaim each other by refcounting.
    """


def def_scope(outer_ctx: dict[str, Any], updates: dict[str, Any]) -> ContextDict:
    """Build a def/region local context that nested defs can weakref."""
    ctx = ContextDict(outer_ctx)
    if updates:
        ctx.update(updates)
    return ctx


def weak_def_ctx(ctx: dict[str, Any]) -> weakref.ReferenceType[dict[str, Any]]:
    """Capture a def's defining context without a strong reference cycle.

    Compiled ``{% def %}`` callables used to default ``_outer_ctx=ctx``. The
    context dict stores the callable, so that default kept both alive until
    cyclic GC. A weakref lets refcounting reclaim the pair after render.
    """
    if not isinstance(ctx, ContextDict):
        raise TypeError("def context must be a ContextDict")
    return weakref.ref(ctx)


def resolve_def_ctx(outer_ctx: Any) -> dict[str, Any]:
    """Return the live defining context for a compiled ``{% def %}`` call."""
    if isinstance(outer_ctx, dict):
        return outer_ctx
    resolved = outer_ctx() if callable(outer_ctx) else None
    if isinstance(resolved, dict):
        return resolved
    from kida.exceptions import ErrorCode, TemplateRuntimeError

    raise TemplateRuntimeError(
        "Component context is no longer available",
        code=ErrorCode.RUNTIME_ERROR,
        suggestion="Call components during the render that defined them.",
    )


def rebind_def_ctx(namespace: ContextDict) -> None:
    """Point compiled defs in *namespace* at that namespace's weakref.

    Imported macros outlive the temporary import context. Rebinding keeps
    sibling calls working after the import frame returns, without a cycle.
    """
    ref = weak_def_ctx(namespace)
    for value in namespace.values():
        kwdefaults = getattr(value, "__kwdefaults__", None)
        if isinstance(kwdefaults, dict) and "_outer_ctx" in kwdefaults:
            kwdefaults["_outer_ctx"] = ref


# Add to STATIC_NAMESPACE after functions are defined
STATIC_NAMESPACE["_record_filter"] = record_filter_usage
STATIC_NAMESPACE["_record_macro"] = record_macro_usage
STATIC_NAMESPACE["_weak_def_ctx"] = weak_def_ctx
STATIC_NAMESPACE["_resolve_def_ctx"] = resolve_def_ctx
STATIC_NAMESPACE["_def_scope"] = def_scope


def lookup(ctx: dict[str, Any], var_name: str) -> Any:
    """Look up a variable in strict mode.

    In strict mode, undefined variables raise UndefinedError instead
    of silently returning None. This catches typos and missing variables
    early, improving debugging experience.

    Performance:
        - Fast path (defined var): O(1) dict lookup, no imports
        - Error path: Raises UndefinedError with template context
    """
    try:
        return ctx[var_name]
    except KeyError:
        # Defer imports to error path — avoids ~4 dict lookups per call
        # on the hot path (sys.modules + getattr per import).
        from kida.exceptions import build_source_snippet
        from kida.render_context import get_render_context

        # Get template context from RenderContext for better error messages
        render_ctx = get_render_context()
        template_name = render_ctx.template_name if render_ctx else None
        lineno = render_ctx.line if render_ctx else None
        source = render_ctx.source if render_ctx else None
        snippet = build_source_snippet(source, lineno) if source and lineno else None
        template_stack = list(render_ctx.template_stack) if render_ctx else []
        component_stack = list(render_ctx.component_stack) if render_ctx else []
        declared = render_ctx.declared_definitions if render_ctx else None
        raise UndefinedError(
            var_name,
            template_name,
            lineno,
            available_names=frozenset(ctx.keys()),
            source_snippet=snippet,
            template_stack=template_stack,
            component_stack=component_stack,
            declared_definitions=declared,
        ) from None


def lookup_scope(
    ctx: dict[str, Any], scope_stack: list[dict[str, Any]], var_name: str, optional: bool = False
) -> Any:
    """Lookup variable in scope stack (top to bottom), then ctx.

    Checks scopes from innermost to outermost, then falls back to ctx.
    Direct optional reads return UNDEFINED on a miss. Ordinary reads stay strict.
    """
    # Fast path: when scope_stack is empty (the common case at top level
    # and in templates without {% set %} inside control flow), skip the
    # reversed() iterator and go straight to ctx.
    if scope_stack:
        for scope in reversed(scope_stack):
            if var_name in scope:
                return scope[var_name]

    # Fall back to ctx
    if var_name in ctx:
        return ctx[var_name]

    if optional:
        return UNDEFINED

    # Not found - raise UndefinedError with available names for suggestions
    from kida.exceptions import build_source_snippet
    from kida.render_context import get_render_context

    render_ctx = get_render_context()
    template_name = render_ctx.template_name if render_ctx else None
    lineno = render_ctx.line if render_ctx else None
    source = render_ctx.source if render_ctx else None
    snippet = build_source_snippet(source, lineno) if source and lineno else None
    template_stack = list(render_ctx.template_stack) if render_ctx else []
    component_stack = list(render_ctx.component_stack) if render_ctx else []

    all_names: set[str] = set(ctx.keys())
    for scope in scope_stack:
        all_names.update(scope.keys())

    declared = render_ctx.declared_definitions if render_ctx else None
    raise UndefinedError(
        var_name,
        template_name,
        lineno,
        available_names=frozenset(all_names),
        source_snippet=snippet,
        template_stack=template_stack,
        component_stack=component_stack,
        declared_definitions=declared,
    ) from None


def default_safe(
    value_fn: Callable[[], object],
    default_value: object = "",
    boolean: bool = False,
) -> object:
    """Safe default filter that works with strict mode.

    In strict mode, the value expression might raise UndefinedError.
    This helper catches that and returns the default value.

    Args:
        value_fn: A lambda that evaluates the value expression
        default_value: The fallback value if undefined or None/falsy
        boolean: If True, check for falsy values; if False, check for None only

    Returns:
        The value if defined and valid, otherwise the default
    """
    try:
        value = value_fn()
    except UndefinedError:
        return default_value

    # Apply default filter logic
    if boolean:
        # Return default if value is falsy (bool(_Undefined) is False)
        return value or default_value
    else:
        # Return default only if value is None or _Undefined
        return value if (value is not None and not isinstance(value, _Undefined)) else default_value


def is_defined(value_fn: Callable[[], object]) -> bool:
    """Check if a value is defined in strict mode.

    In strict mode, we need to catch UndefinedError to determine
    if a variable is defined.

    A value is considered *undefined* when:
    - The variable doesn't exist (raises UndefinedError)
    - The value is ``None``
    - The value is the ``_Undefined`` sentinel (failed attribute access)

    This means ``obj.missing_attr is defined`` correctly returns False
    even when ``obj`` itself exists, because ``_safe_getattr`` returns
    the ``UNDEFINED`` sentinel for missing attributes.

    Args:
        value_fn: A lambda that evaluates the value expression

    Returns:
        True if the value is defined, False otherwise
    """
    try:
        value = value_fn()
        return value is not None and not isinstance(value, _Undefined)
    except UndefinedError:
        return False


def coalesce_attr(
    getter: Callable[[object, str], object], obj: object, name: str, fallback: object
) -> object:
    """Evaluate a local's attribute with a literal fallback and the active getter."""
    try:
        value = getter(obj, name)
    except UndefinedError:
        return fallback
    return fallback if value is None or isinstance(value, _Undefined) else value


def null_coalesce(left_fn: Callable[[], object], right_fn: Callable[[], object]) -> object:
    """Safe null coalescing that handles undefined variables.

    In strict mode, the left expression might raise UndefinedError.
    This helper catches that and returns the right value.

    Unlike the default filter:
    - Returns right ONLY if left is None or undefined
    - Does NOT treat falsy values (0, '', False, []) as needing replacement

    Args:
        left_fn: A lambda that evaluates the left expression
        right_fn: A lambda that evaluates the right expression (lazy)

    Returns:
        The left value if defined and not None, otherwise the right value
    """
    try:
        value = left_fn()
    except UndefinedError:
        return right_fn()

    # Return right only if left is None or _Undefined (failed attribute access)
    return value if (value is not None and not isinstance(value, _Undefined)) else right_fn()


def spaceless(html: str) -> str:
    """Remove whitespace between HTML tags.

    RFC: kida-modern-syntax-features

    Example:
        {% spaceless %}
        <ul>
            <li>a</li>
        </ul>
        {% end %}
        Output: <ul><li>a</li></ul>
    """
    return _html_spaceless(html)


def add_polymorphic(left: Any, right: Any) -> str:
    """Polymorphic + operator with safe string-concatenation fallback.

    Goals:
    - Keep natural Python behavior for compatible operand types (`list + list`,
      `tuple + tuple`, etc.).
    - Support Jinja-style string ergonomics (`count + " items"`).
    - Avoid silently stringifying collection arithmetic, which can explode output.

    Args:
        left: Left operand
        right: Right operand

    Returns:
        `left + right` using Python semantics, except string concatenation fallback
        when one operand is string-like.
    """
    # Treat bool like Python does: it participates in numeric addition.
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        return left + right

    # Keep Jinja-like ergonomics for mixed string arithmetic.
    # Use markup_concat to preserve Markup safety (prevents double-escaping).
    if isinstance(left, str) or isinstance(right, str):
        return markup_concat(left, right)

    # Preserve Python behavior for compatible non-string types
    # (e.g. list + list, tuple + tuple), and let incompatible combinations
    # raise a normal TypeError instead of being stringified.
    return left + right


def coerce_numeric(value: object) -> int | float:
    """Coerce value to numeric type for arithmetic operations.

    Handles Markup objects (from macros) and strings that represent numbers.
    This prevents string multiplication when doing arithmetic with macro results.

    Example:
        macro returns Markup('  24  ')
        coerce_numeric(Markup('  24  ')) -> 24

    Args:
        value: Any value, typically Markup from macro or filter result

    Returns:
        int if value parses as integer, float if decimal, 0 for non-numeric
    """
    # Undefined sentinel → 0
    if isinstance(value, _Undefined):
        return 0

    # Fast path: already numeric (but not bool, which is a subclass of int)
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value

    # Convert to string and strip whitespace
    s = str(value).strip()

    # Try int first (more common), then float
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            # Non-numeric string defaults to 0
            return 0


def str_safe(value: Any) -> str:
    """Convert value to string, treating None as empty string.

    This is used for template output so that optional chaining
    expressions that evaluate to None produce empty output rather
    than the literal string 'None'.

    Preserves Markup instances (and objects with __html__) so that
    the escape function can detect them and avoid double-escaping.

    RFC: kida-modern-syntax-features — needed for optional chaining.
    """
    if value is None:
        return ""
    if hasattr(value, "__html__"):
        return value
    return str(value)


def consume(key: str, default: Any = None) -> Any:
    """Read a value from the nearest ``{% provide %}`` ancestor.

    Template-level function that reads from the RenderContext provider
    stack. Returns *default* if no provider is active for *key*.

    Example::

        {% provide color = "red" %}
            {{ consume("color") }}  {# outputs: red #}
        {% end %}
    """
    from kida.render_context import get_render_context

    rc = get_render_context()
    if rc is None:
        return default
    return rc.consume(key, default)


def optional_call(
    callee: Callable[..., object] | _Undefined | None,
    *args: object,
    **kwargs: object,
) -> object:
    """Call callee only if it is not None or UNDEFINED.

    Used for obj?.method() so that when obj is None or obj.attr is UNDEFINED,
    the call short-circuits and returns UNDEFINED (outputs as "").
    """
    if callee is None or callee is UNDEFINED:
        return UNDEFINED
    return cast("Callable[..., object]", callee)(*args, **kwargs)
