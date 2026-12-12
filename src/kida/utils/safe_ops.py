"""Size guards for template arithmetic that can exhaust CPU or memory.

A template (or a value reaching it through the render context) can ask Python
for `9 ** 9 ** 9`, `'a' * 10**12` or `range(10**12)` and Python will
try to build the result, eating memory until the machine dies. The helpers here
refuse those operations *before* they run:

- `pow_exceeds` and `mul_exceeds` predict the size of the result from
  the operands, so the check costs a few integer operations and never builds it.
- `make_arithmetic_guards` binds the predicates to one Environment's limits and returns
  the callables generated template code uses at render time.
- `fold_is_bounded` is the stricter check the compile-time constant folder uses, so
  compiling `{{ 9 ** 9 ** 9 }}` never hangs the compiler.

This module has no import-time kida dependencies so the compiler, the partial
evaluator, the sandbox and the environment can all use it without cycles.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cache
from typing import TYPE_CHECKING, Any, Final, NoReturn

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

# Environment defaults. A result of 1,000,000 bits is ~300k decimal digits: far
# beyond real template arithmetic, and computing it takes microseconds. 10M items
# is ~80 MB for a list and 10 MB for a string.
DEFAULT_MAX_INT_BITS: Final = 1_000_000
DEFAULT_MAX_SEQUENCE_SIZE: Final = 10_000_000

# SandboxedEnvironment defaults: tighter, because sandboxed templates are the
# ones written by someone you do not fully trust.
SANDBOX_MAX_INT_BITS: Final = 100_000
SANDBOX_MAX_SEQUENCE_SIZE: Final = 1_000_000

# The compile-time constant folder never builds a bigger value than this, no
# matter how the Environment limits are set. Anything larger is left for render
# time, where the Environment limits decide.
FOLD_MAX_INT_BITS: Final = 65_536
FOLD_MAX_SEQUENCE_SIZE: Final = 100_000

_SEQUENCE_TYPES: Final = (str, bytes, bytearray, list, tuple)


def validate_limit(name: str, value: object) -> None:
    """Raise if `value` is not a positive int or None (None disables the limit)."""
    if value is None:
        return
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        msg = f"{name} must be a positive integer or None (unlimited), got {value!r}"
        raise ValueError(msg)


def pow_exceeds(base: Any, exponent: Any, max_bits: int) -> bool:
    """Return True when `base ** exponent` would build an int wider than `max_bits`.

    Only an integer raised to a positive integer power can build a giant int.
    Every other operand mix (floats, negative exponents, non-numbers) is left to
    Python.
    """
    if not (isinstance(base, int) and isinstance(exponent, int)) or exponent <= 0:
        return False
    magnitude = abs(base)
    if magnitude <= 1:
        return False
    if exponent >= max_bits:
        # magnitude >= 2, so the result has at least exponent + 1 bits.
        return True
    return exponent * math.log2(magnitude) > max_bits


def mul_exceeds(left: Any, right: Any, max_bits: int | None, max_size: int | None) -> str | None:
    """Return `'int'` or `'sequence'` when `left * right` is over a limit, else None."""
    if isinstance(left, int):
        if isinstance(right, int):
            # A product of an n-bit and an m-bit integer has n + m - 1 or n + m bits.
            if max_bits is not None and left.bit_length() + right.bit_length() - 1 > max_bits:
                return "int"
            return None
        if max_size is not None and isinstance(right, _SEQUENCE_TYPES) and left > 0:
            return "sequence" if len(right) * left > max_size else None
    elif max_size is not None and isinstance(left, _SEQUENCE_TYPES):
        if isinstance(right, int) and right > 0 and len(left) * right > max_size:
            return "sequence"
    return None


def range_length(r: range) -> int:
    """Return `len(r)` without OverflowError for ranges longer than sys.maxsize."""
    try:
        return len(r)
    except OverflowError:
        return (r.stop - r.start + r.step - (1 if r.step > 0 else -1)) // r.step


_fold_limits: ContextVar[tuple[int, int]] = ContextVar(
    "kida_fold_limits", default=(FOLD_MAX_INT_BITS, FOLD_MAX_SEQUENCE_SIZE)
)


@contextmanager
def fold_limits(max_int_bits: int | None, max_sequence_size: int | None) -> Iterator[None]:
    """Make the constant folder honour an Environment's limits while it runs.

    The folder never builds more than FOLD_MAX_INT_BITS / FOLD_MAX_SEQUENCE_SIZE,
    and never more than the Environment would allow at render time, so a folded
    constant cannot slip past a limit the Environment set lower.
    """
    bits = FOLD_MAX_INT_BITS if max_int_bits is None else min(FOLD_MAX_INT_BITS, max_int_bits)
    size = (
        FOLD_MAX_SEQUENCE_SIZE
        if max_sequence_size is None
        else min(FOLD_MAX_SEQUENCE_SIZE, max_sequence_size)
    )
    token = _fold_limits.set((bits, size))
    try:
        yield
    finally:
        _fold_limits.reset(token)


def fold_is_bounded(op: str, left: Any, right: Any) -> bool:
    """Return False when constant-folding `left op right` could blow up CPU or memory."""
    if op not in ("**", "*"):
        return True
    bits, size = _fold_limits.get()
    if op == "**":
        return not pow_exceeds(left, right, bits)
    return mul_exceeds(left, right, bits, size) is None


@dataclass(frozen=True, slots=True)
class ArithmeticGuards:
    """Render-time guard callables bound to one set of limits."""

    mul: Callable[[Any, Any], Any]
    pow: Callable[[Any, Any], Any]
    add: Callable[[Callable[[Any, Any], Any]], Callable[[Any, Any], Any]]
    range: Callable[..., range]
    max_int_bits: int | None
    max_sequence_size: int | None


def raise_size_limit(what: str, limit: int, unit: str, setting: str) -> NoReturn:
    """Raise a SizeLimitError that names the limit, the setting and the template location."""
    from kida.exceptions import ErrorCode, SizeLimitError, build_source_snippet
    from kida.render_context import get_render_context

    template_name = None
    lineno = None
    snippet = None
    template_stack: list[tuple[str, int]] = []
    component_stack: list[tuple[str, int, str]] = []
    render_ctx = get_render_context()
    if render_ctx is not None:
        template_name = render_ctx.template_name
        lineno = render_ctx.line or None
        template_stack = list(render_ctx.template_stack)
        component_stack = list(render_ctx.component_stack)
        if render_ctx.source and lineno:
            snippet = build_source_snippet(render_ctx.source, lineno)
    raise SizeLimitError(
        f"{what} would exceed the {setting} limit of {limit:,} {unit}",
        limit=limit,
        setting=setting,
        template_name=template_name,
        lineno=lineno,
        source_snippet=snippet,
        template_stack=template_stack,
        component_stack=component_stack,
        suggestion=(
            f"Use smaller operands, raise Environment({setting}=...) if this is intentional, "
            f"or pass {setting}=None to turn the check off."
        ),
        code=ErrorCode.SIZE_LIMIT,
    )


def guard_size_filters(filters: dict[str, Any], defaults: dict[str, Any], max_size: int) -> None:
    """Wrap the built-in filters that allocate a size taken from their arguments.

    `center` and `indent` pad by a width, `batch` pads to a line count and `slice` builds one
    list per slice, so a huge argument allocates a huge result. Only entries that
    are still the stock implementation are wrapped; a filter the application
    replaced is left alone.
    """

    def wrap(name: str, check: Callable[..., bool], what: str) -> None:
        original = defaults.get(name)
        if original is None or filters.get(name) is not original:
            return

        def guarded(value: Any, *args: Any, **kwargs: Any) -> Any:
            if check(value, *args, **kwargs):
                raise_size_limit(what, max_size, "items", "max_sequence_size")
            return original(value, *args, **kwargs)

        guarded.__name__ = getattr(original, "__name__", name)
        guarded.__doc__ = getattr(original, "__doc__", None)
        filters[name] = guarded

    def too_wide(width: Any) -> bool:
        return isinstance(width, int) and not isinstance(width, bool) and width > max_size

    wrap("center", lambda value, width=80: too_wide(width), "center filter width")
    wrap(
        "indent",
        lambda value, width=4, first=False: (
            isinstance(width, int)
            and width > 0
            and width * (str(value).count("\\n") + 1) > max_size
        ),
        "indent filter result",
    )
    wrap(
        "batch",
        lambda value, linecount, fill_with=None: fill_with is not None and too_wide(linecount),
        "batch filter padding",
    )
    wrap("slice", lambda value, slices, fill_with=None: too_wide(slices), "slice filter result")


@cache
def make_arithmetic_guards(
    max_int_bits: int | None, max_sequence_size: int | None
) -> ArithmeticGuards:
    """Build the render-time `*`, `**`, `+`/`~` and `range()` guards for these limits."""
    bits = max_int_bits
    size = max_sequence_size

    # The hot paths below keep plain int/float operands to a couple of type checks
    # and no nested calls; everything else goes through the full predicates.
    int_bit_budget = bits + 1 if bits is not None else None

    def guarded_mul(left: Any, right: Any) -> Any:
        if type(left) is int and type(right) is int:
            if int_bit_budget is not None and (
                left.bit_length() + right.bit_length() > int_bit_budget
            ):
                raise_size_limit("Integer product", bits or 0, "bits", "max_int_bits")
            return left * right
        over = mul_exceeds(left, right, bits, size)
        if over is not None:
            if over == "int":
                raise_size_limit("Integer product", bits or 0, "bits", "max_int_bits")
            raise_size_limit("Repeated sequence", size or 0, "items", "max_sequence_size")
        return left * right

    def guarded_pow(left: Any, right: Any) -> Any:
        if (
            bits is not None
            and type(left) is int
            and type(right) is int
            and right > 0
            and abs(left).bit_length() * right > bits
            and pow_exceeds(left, right, bits)
        ):
            raise_size_limit("Exponentiation result", bits, "bits", "max_int_bits")
        return left**right

    def guard_growth(func: Callable[[Any, Any], Any]) -> Callable[[Any, Any], Any]:
        if size is None:
            return func

        def grown(left: Any, right: Any) -> Any:
            if type(left) is int and type(right) is int:
                return left + right  # numeric + never builds a sequence
            result = func(left, right)
            if isinstance(result, _SEQUENCE_TYPES) and len(result) > size:
                raise_size_limit("Concatenated value", size, "items", "max_sequence_size")
            return result

        return grown

    def guarded_range(*args: Any) -> range:
        r = range(*args)
        if size is not None and range_length(r) > size:
            raise_size_limit("range()", size, "items", "max_sequence_size")
        return r

    return ArithmeticGuards(
        mul=guarded_mul if (bits is not None or size is not None) else _plain_mul,
        pow=guarded_pow if bits is not None else _plain_pow,
        add=guard_growth,
        range=guarded_range if size is not None else range,
        max_int_bits=bits,
        max_sequence_size=size,
    )


def _plain_mul(left: Any, right: Any) -> Any:
    return left * right


def _plain_pow(left: Any, right: Any) -> Any:
    return left**right
