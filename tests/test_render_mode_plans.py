"""Contracts for immutable block render-mode strategy planning."""

from __future__ import annotations

import ast
import hashlib

import pytest

from kida import DictLoader, Environment
from kida.compiler import Compiler
from kida.compiler.stream_transform import (
    BlockFunctionVariants,
    BlockLoweringStrategy,
    plan_block_render_modes,
)
from kida.lexer import Lexer
from kida.nodes import (
    Block,
    Cache,
    CallBlock,
    Capture,
    Const,
    Data,
    Def,
    DefParam,
    Filter,
    FilterBlock,
    Node,
    Push,
    Region,
    Spaceless,
    Try,
)
from kida.parser import Parser

AST_CASES = (
    (
        "plain",
        {"plain": "{% block content %}Hello {{ name }}{% end %}"},
        "plain",
        "b8a82ac1d79dfff2",
        "075fbbd2e9623f2c",
    ),
    (
        "capture",
        {
            "capture": (
                "{% block content %}{% capture message %}Hi {{ name }}{% end %}"
                "{{ message }}{% end %}"
            )
        },
        "capture",
        "17feb42fcde3d9d8",
        "3d8e53fe84118875",
    ),
    (
        "region",
        {"region": ('{% region panel(name) %}<p>{{ name }}</p>{% end %}{{ panel("x") }}')},
        "region",
        "319763b427a0e90f",
        "c8690ec35716e6b2",
    ),
    (
        "async",
        {"async": ("{% block content %}{% async for item in items %}{{ item }}{% end %}{% end %}")},
        "async",
        "da10c61a10540e10",
        "fa10684b2c1e3820",
    ),
    (
        "inheritance",
        {
            "base": "{% block content %}Base{% end %}",
            "child": '{% extends "base" %}{% block content %}Child{% end %}',
        },
        "child",
        "35bdaefc06ab71da",
        "8259eda1b126565e",
    ),
    (
        "cache_filter",
        {
            "cache_filter": (
                '{% block cached %}{% cache "key" %}Hello {{ name }}{% end %}{% end %}'
                "{% block filtered %}{% filter upper %}Hi {{ name }}{% end %}{% end %}"
            )
        },
        "cache_filter",
        "256cfb522ef48654",
        "6d675c5428a45ae7",
    ),
    (
        "special_blocks",
        {
            "special_blocks": (
                "{% block content %}"
                "{% capture message %}Hi {{ name }}{% end %}"
                "{% spaceless %}<div> <span>{{ message }}</span> </div>{% end %}"
                '{% push "scripts" %}<script>{{ name }}</script>{% end %}'
                '{% stack "scripts" %}'
                "{% end %}"
            )
        },
        "special_blocks",
        "e1899843c72d64e1",
        "84cdb059d42b8e65",
    ),
    (
        "error_boundary",
        {
            "error_boundary": (
                "{% try %}Hello {{ name }}{% fallback err %}Fallback {{ err.type }}{% end %}"
            )
        },
        "error_boundary",
        "125b59591760bb0b",
        "0cd6802a6dfbfabb",
    ),
    (
        "error_boundary_block",
        {
            "error_boundary_block": (
                "{% block content %}"
                "{% try %}Hello {{ name }}"
                "{% fallback err %}Fallback {{ err.type }}{% end %}"
                "{% end %}"
            )
        },
        "error_boundary_block",
        "717132f4a7b8ef44",
        "1829553a9001cc13",
    ),
)


class _FailingChildCompiler(Compiler):
    def _compile_node(self, node: Node) -> list[ast.stmt]:
        raise RuntimeError(f"stop on {type(node).__name__}")


class _RecordingChildCompiler(_FailingChildCompiler):
    def __init__(self, env: Environment) -> None:
        super().__init__(env)
        self.seen_streaming: list[bool] = []
        self.seen_async: list[bool] = []

    def _compile_node(self, node: Node) -> list[ast.stmt]:
        self.seen_streaming.append(self._streaming)
        self.seen_async.append(self._async_mode)
        return super()._compile_node(node)


class _FailingExpressionCompiler(Compiler):
    def _compile_expr(self, node: Node, store: bool = False) -> ast.expr:
        raise RuntimeError(f"stop on {type(node).__name__}")


@pytest.mark.parametrize("is_region", [False, True])
@pytest.mark.parametrize("rebinds_append", [False, True])
@pytest.mark.parametrize("template_has_regions", [False, True])
@pytest.mark.parametrize("template_has_async", [False, True])
def test_block_render_mode_plan_covers_complete_decision_matrix(
    *,
    is_region: bool,
    rebinds_append: bool,
    template_has_regions: bool,
    template_has_async: bool,
) -> None:
    plan = plan_block_render_modes(
        is_region=is_region,
        rebinds_append=rebinds_append,
        template_has_regions=template_has_regions,
        template_has_async=template_has_async,
    )

    direct_stream = is_region or rebinds_append or template_has_regions
    direct_async_stream = direct_stream or template_has_async
    assert (plan.stream is BlockLoweringStrategy.COMPILE_DIRECT) is direct_stream
    assert (plan.async_stream is BlockLoweringStrategy.COMPILE_DIRECT) is direct_async_stream


def test_block_render_mode_plan_is_frozen() -> None:
    plan = plan_block_render_modes(
        is_region=False,
        rebinds_append=False,
        template_has_regions=False,
        template_has_async=False,
    )

    assert type(plan).__dataclass_params__.frozen is True


def test_block_function_variants_have_typed_frozen_contract() -> None:
    compiler = Compiler(Environment())
    block = Block(
        lineno=1,
        col_offset=0,
        name="content",
        body=(
            Capture(
                lineno=1,
                col_offset=0,
                name="message",
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
    )

    variants = compiler._lower_block_function_variants(
        "content",
        block,
        template_has_regions=False,
    )

    assert isinstance(variants, BlockFunctionVariants)
    assert type(variants).__dataclass_params__.frozen is True
    assert variants.sync.name == "_block_content"
    assert variants.stream.name == "_block_content_stream"
    assert variants.async_stream.name == "_block_content_stream_async"
    assert compiler._streaming is False
    assert compiler._async_mode is False


def test_lowering_mode_restores_nested_state() -> None:
    compiler = Compiler(Environment())

    with compiler._lowering_mode(streaming=True):
        assert compiler._streaming is True
        assert compiler._async_mode is False
        with compiler._lowering_mode(streaming=False, async_mode=True):
            assert compiler._streaming is False
            assert compiler._async_mode is True
        assert compiler._streaming is True
        assert compiler._async_mode is False

    assert compiler._streaming is False
    assert compiler._async_mode is False


def test_lowering_mode_restores_state_after_exception() -> None:
    compiler = Compiler(Environment())
    compiler._streaming = True

    with (
        pytest.raises(RuntimeError, match="stop"),
        compiler._lowering_mode(streaming=False, async_mode=True),
    ):
        raise RuntimeError("stop")

    assert compiler._streaming is True
    assert compiler._async_mode is False


def test_lowering_mode_state_is_per_compiler_instance() -> None:
    first = Compiler(Environment())
    second = Compiler(Environment())

    with first._lowering_mode(streaming=True, async_mode=True):
        assert first._streaming is True
        assert first._async_mode is True
        assert second._streaming is False
        assert second._async_mode is False


@pytest.mark.parametrize(
    ("method_name", "node"),
    [
        (
            "_compile_cache",
            Cache(
                lineno=1,
                col_offset=0,
                key=Const(lineno=1, col_offset=0, value="key"),
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
        (
            "_compile_filter_block",
            FilterBlock(
                lineno=1,
                col_offset=0,
                filter=Filter(
                    lineno=1,
                    col_offset=0,
                    value=Const(lineno=1, col_offset=0, value=""),
                    name="upper",
                ),
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
    ],
)
def test_caching_body_failure_restores_streaming_mode(
    method_name: str,
    node: Cache | FilterBlock,
) -> None:
    compiler = _FailingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True

    with pytest.raises(RuntimeError, match="stop on Data"):
        getattr(compiler, method_name)(node)

    assert compiler._streaming is True
    assert compiler._async_mode is True


@pytest.mark.parametrize(
    ("method_name", "node"),
    [
        (
            "_compile_capture",
            Capture(
                lineno=1,
                col_offset=0,
                name="message",
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
        (
            "_compile_spaceless",
            Spaceless(
                lineno=1,
                col_offset=0,
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
        (
            "_compile_push",
            Push(
                lineno=1,
                col_offset=0,
                stack_name="scripts",
                body=(Data(lineno=1, col_offset=0, value="body"),),
            ),
        ),
    ],
)
def test_special_block_body_failure_restores_streaming_mode(
    method_name: str,
    node: Capture | Push | Spaceless,
) -> None:
    compiler = _FailingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True

    with pytest.raises(RuntimeError, match="stop on Data"):
        getattr(compiler, method_name)(node)

    assert compiler._streaming is True
    assert compiler._async_mode is True


def test_error_boundary_body_failure_restores_streaming_mode() -> None:
    compiler = _FailingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True
    node = Try(
        lineno=1,
        col_offset=0,
        body=(Data(lineno=1, col_offset=0, value="body"),),
        fallback=(Data(lineno=1, col_offset=0, value="fallback"),),
    )

    with pytest.raises(RuntimeError, match="stop on Data"):
        compiler._compile_try(node)

    assert compiler._streaming is True
    assert compiler._async_mode is True


def test_slot_callback_body_failure_restores_async_mode_and_cleanup() -> None:
    compiler = _RecordingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True
    compiler._cached_vars = {"cached"}
    outer_caller = ast.Name(id="_outer", ctx=ast.Load())
    compiler._def_caller_stack.append(outer_caller)
    node = CallBlock(
        lineno=1,
        col_offset=0,
        call=Const(lineno=1, col_offset=0, value=None),
        slots={"default": (Data(lineno=1, col_offset=0, value="body"),)},
    )

    with pytest.raises(RuntimeError, match="stop on Data"):
        compiler._compile_call_block(node)

    assert compiler.seen_streaming == [False]
    assert compiler.seen_async == [False]
    assert compiler._streaming is True
    assert compiler._async_mode is True
    assert compiler._cached_vars == {"cached"}
    assert compiler._outer_caller_expr is None
    assert compiler._def_caller_stack == [outer_caller]


def test_call_expression_failure_restores_macro_instrumentation_mode() -> None:
    compiler = _FailingExpressionCompiler(Environment())
    compiler._skip_macro_instrumentation = False
    node = CallBlock(
        lineno=1,
        col_offset=0,
        call=Const(lineno=1, col_offset=0, value=None),
        slots={},
    )

    with pytest.raises(RuntimeError, match="stop on Const"):
        compiler._compile_call_block(node)

    assert compiler._skip_macro_instrumentation is False


def test_def_body_failure_restores_lowering_mode_and_bound_locals() -> None:
    compiler = _FailingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True
    compiler._locals = {"existing"}
    node = Def(
        lineno=1,
        col_offset=0,
        name="card",
        params=(DefParam(lineno=1, col_offset=0, name="title"),),
        body=(Data(lineno=1, col_offset=0, value="body"),),
    )

    with pytest.raises(RuntimeError, match="stop on Data"):
        compiler._compile_def(node)

    assert compiler._streaming is True
    assert compiler._async_mode is True
    assert compiler._locals == {"existing"}
    assert compiler._def_caller_stack == []


def test_region_body_failure_restores_lowering_mode_and_bound_locals() -> None:
    compiler = _FailingChildCompiler(Environment())
    compiler._streaming = True
    compiler._async_mode = True
    compiler._locals = {"existing"}
    node = Region(
        lineno=1,
        col_offset=0,
        name="panel",
        params=(DefParam(lineno=1, col_offset=0, name="title"),),
        body=(Data(lineno=1, col_offset=0, value="body"),),
    )

    with pytest.raises(RuntimeError, match="stop on Data"):
        compiler._make_region_function("panel", node)

    assert compiler._streaming is True
    assert compiler._async_mode is True
    assert compiler._locals == {"existing"}


def _walk_nested(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[list[ast.Yield], int]:
    """Return yields and ``_append`` calls that live inside nested callables."""
    yields: list[ast.Yield] = []
    append_calls = 0

    def walk(node: ast.AST, *, nested: bool) -> None:
        nonlocal append_calls
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                walk(child, nested=True)
                continue
            if nested and isinstance(child, ast.Yield):
                yields.append(child)
            if (
                nested
                and isinstance(child, ast.Call)
                and isinstance(child.func, ast.Name)
                and child.func.id == "_append"
            ):
                append_calls += 1
            walk(child, nested=nested)

    walk(function, nested=False)
    return yields, append_calls


def _compile_page(source: str) -> ast.Module:
    env = Environment(loader=DictLoader({"page": source}))
    tokens = list(Lexer(source, env._lexer_config).tokenize())
    tree = Parser(tokens, "page", source=source, autoescape=True).parse()
    return Compiler(env)._compile_template(tree)


def _outer_yield_values(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> list[ast.expr | None]:
    """Return yield values that belong to *function* itself, not nested callables."""
    values: list[ast.expr | None] = []

    def walk(node: ast.AST, *, nested: bool) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda):
                walk(child, nested=True)
                continue
            if not nested and isinstance(child, ast.Yield):
                values.append(child.value)
            walk(child, nested=nested)

    walk(function, nested=False)
    return values


def _assert_slot_callback_stays_a_string_builder(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
) -> None:
    nested_yields, append_calls = _walk_nested(function)
    assert nested_yields == []
    assert append_calls > 0
    assert any(isinstance(value, ast.Call) for value in _outer_yield_values(function))


def test_streaming_slot_callbacks_stay_string_builders() -> None:
    """Direct and transformed stream functions yield the call, not the slot body."""
    block_source = (
        '{% from "components" import wrap %}'
        '{% block content %}{% call wrap("imported") %}slot{% end %}{% endblock %}'
    )
    root_source = '{% from "components" import wrap %}{% call wrap("imported") %}slot{% end %}'

    def functions_of(source: str) -> dict[str, ast.FunctionDef | ast.AsyncFunctionDef]:
        return {
            node.name: node
            for node in _compile_page(source).body
            if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
        }

    block_functions = functions_of(block_source)
    root_functions = functions_of(root_source)
    for name in ("_block_content_stream", "_block_content_stream_async"):
        _assert_slot_callback_stays_a_string_builder(block_functions[name])
    _assert_slot_callback_stays_a_string_builder(root_functions["render_stream"])


def _generated_ast_hash(
    templates: dict[str, str],
    entry: str,
    *,
    include_attributes: bool,
) -> str:
    source = templates[entry]
    env = Environment(loader=DictLoader(templates))
    tokens = list(Lexer(source, env._lexer_config).tokenize())
    tree = Parser(
        tokens,
        entry,
        source=source,
        autoescape=env.select_autoescape(entry),
    ).parse()
    module = Compiler(env)._compile_template(tree)
    ast.fix_missing_locations(module)
    dump = ast.dump(module, include_attributes=include_attributes, indent=2)
    return hashlib.sha256(dump.encode()).hexdigest()[:16]


@pytest.mark.parametrize(
    ("case_name", "templates", "entry", "structural_hash", "location_hash"),
    AST_CASES,
)
def test_render_mode_plans_preserve_generated_ast_and_locations(
    case_name: str,
    templates: dict[str, str],
    entry: str,
    structural_hash: str,
    location_hash: str,
) -> None:
    assert _generated_ast_hash(templates, entry, include_attributes=False) == structural_hash, (
        case_name
    )
    assert _generated_ast_hash(templates, entry, include_attributes=True) == location_hash, (
        case_name
    )
