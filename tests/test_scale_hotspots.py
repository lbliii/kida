"""Fast paths for _outer_ctx detection must agree with inspect.signature."""

from __future__ import annotations

import ast
import copy
import functools
import inspect
from collections.abc import Callable

import pytest

from kida import DictLoader, Environment
from kida.compiler.utils import fix_missing_locations_fast
from kida.template.render_helpers import _needs_outer_ctx


def _reference(fn: Callable[..., object]) -> bool:
    try:
        return "_outer_ctx" in inspect.signature(fn).parameters
    except ValueError, TypeError:
        return False


def _with_outer(a, b=1, *, _caller=None, _outer_ctx=None): ...
def _positional_outer(_outer_ctx, a): ...
def _star_args(a, *args, **kwargs): ...
def _star_named(*_outer_ctx): ...
def _kw_named(**_outer_ctx): ...
def _local_named(a):
    _outer_ctx = 1
    return _outer_ctx


def _wrapped_target(*, _outer_ctx): ...


@functools.wraps(_wrapped_target)
def _wrapper(*args, **kwargs): ...


def _signature_override(a): ...


_signature_override.__signature__ = inspect.Signature(  # type: ignore[attr-defined]
    [inspect.Parameter("_outer_ctx", inspect.Parameter.KEYWORD_ONLY)]
)


class _Callable:
    def __call__(self, _outer_ctx=None): ...

    def method(self, _outer_ctx=None): ...


CALLABLES = [
    _with_outer,
    _positional_outer,
    _star_args,
    _star_named,
    _kw_named,
    _local_named,
    _wrapper,
    _signature_override,
    functools.partial(_with_outer, 1),
    _Callable(),
    _Callable().method,
    lambda x: x,
    lambda *, _outer_ctx: None,
    len,
    sorted,
    min,
    max,
    sum,
    print,
    "abc".upper,
    dict.fromkeys,
]


@pytest.mark.parametrize("fn", CALLABLES, ids=lambda f: getattr(f, "__name__", type(f).__name__))
def test_needs_outer_ctx_matches_inspect(fn: Callable[..., object]) -> None:
    assert _needs_outer_ctx(fn) is _reference(fn)
    # A second call goes through the per-code cache and must agree.
    assert _needs_outer_ctx(fn) is _reference(fn)


def test_imported_defs_still_see_their_namespace() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib.html": (
                    "{% def inner(x) %}[{{ x }}]{% end %}{% def outer(x) %}{{ inner(x) }}!{% end %}"
                ),
                "page.html": '{% from "lib.html" import outer %}{{ outer("a") }}{{ outer("b") }}',
            }
        ),
        bytecode_cache=False,
    )
    template = env.get_template("page.html")
    assert template.render() == "[a]![b]!"
    assert template.render() == "[a]![b]!"


def test_fix_missing_locations_fast_matches_stdlib() -> None:
    source = (
        "def f(a, *b, c=1, **d):\n"
        "    x = [i for i in range(a) if i % 2]\n"
        "    y = {k: v for k, v in d.items()}\n"
        "    with open(c) as fh:\n"
        "        return (x, y, fh, not a, a < 1 < 2, -a, a if b else c)\n"
    )
    tree = ast.parse(source)
    # Keep real locations on the function only, so inheritance from a located
    # parent and the all-missing case are both exercised.
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef)):
            continue
        for attr in ("lineno", "col_offset", "end_lineno", "end_col_offset"):
            node.__dict__.pop(attr, None)
    expected = copy.deepcopy(tree)
    ast.fix_missing_locations(expected)
    fix_missing_locations_fast(tree)

    assert ast.dump(tree, include_attributes=True) == ast.dump(expected, include_attributes=True)
    compile(tree, "<test>", "exec")
