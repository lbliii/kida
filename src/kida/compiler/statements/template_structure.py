"""Template structure statement compilation for Kida compiler.

Provides mixin for compiling template structure statements (block, include, from_import).

Uses inline TYPE_CHECKING declarations for host attributes.
See: docs/design/rfc-mixin-protocol-typing.md
"""

from __future__ import annotations

import ast
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kida.nodes import Block, FromImport, Globals, Import, Imports, Include, Node


class TemplateStructureMixin:
    """Mixin for compiling template structure statements.

    Host attributes and cross-mixin dependencies are declared via inline
    TYPE_CHECKING blocks.

    """

    # ─────────────────────────────────────────────────────────────────────────
    # Cross-mixin dependencies (type-check only)
    # ─────────────────────────────────────────────────────────────────────────
    if TYPE_CHECKING:
        from kida.environment import Environment

        _env: Environment
        _async_mode: bool
        _streaming: bool
        _block_has_nested_dispatch: bool
        _loop_vars: set[str]

        # From ExpressionCompilationMixin
        def _compile_expr(self, node: Node, store: bool = False) -> ast.expr: ...

        # From Compiler core
        def _emit_output(self, value_expr: ast.expr) -> ast.stmt: ...
        def _compile_node(self, node: Node) -> list[ast.stmt]: ...

    def _yield_from_or_async_for(self, call_expr: ast.expr) -> list[ast.stmt]:
        """Generate yield from (sync) or async for + yield (async).

        In sync streaming mode: yield from call_expr
        In async streaming mode: async for _chunk in call_expr: yield _chunk

        Python doesn't allow yield from inside async def, so async mode
        must use async for + yield instead.
        """
        if getattr(self, "_async_mode", False):
            return [
                ast.AsyncFor(
                    target=ast.Name(id="_chunk", ctx=ast.Store()),
                    iter=call_expr,
                    body=[
                        ast.Expr(
                            value=ast.Yield(
                                value=ast.Name(id="_chunk", ctx=ast.Load()),
                            )
                        ),
                    ],
                    orelse=[],
                )
            ]
        return [ast.Expr(value=ast.YieldFrom(value=call_expr))]

    def _compile_globals(self, node: Globals) -> list[ast.stmt]:
        """Compile {% globals %}...{% end %} inline during full render.

        During render(), the globals body is compiled transparently — its
        statements execute as part of the normal template flow. The separate
        _globals_setup function for render_block() is handled by _compile_template.
        """
        stmts: list[ast.stmt] = []
        for child in node.body:
            stmts.extend(self._compile_node(child))
        return stmts

    def _compile_imports(self, node: Imports) -> list[ast.stmt]:
        """Compile {% imports %}...{% end %} inline during full render.

        Same as {% globals %} — body runs during render(). _globals_setup
        for render_block() is handled by _compile_template.
        """
        stmts: list[ast.stmt] = []
        for child in node.body:
            stmts.extend(self._compile_node(child))
        return stmts

    def _compile_block(self, node: Block) -> list[ast.stmt]:
        """Compile {% block name [if cond] %} ... {% endblock %.

        StringBuilder: _append(_blocks.get('name', _block_name)(ctx, _blocks))
        Streaming: yield from _blocks.get('name', _block_name_stream)(ctx, _blocks)
        Async streaming: async for _chunk in _blocks.get(...): yield _chunk

        Fragment blocks (node.fragment=True) are skipped entirely during
        full template render — they emit no output. The block function is
        still compiled and accessible via render_block().

        Conditional blocks (node.condition is not None) wrap the block
        output in ``if <cond>:``, so the block is only rendered when the
        condition is truthy.
        """
        # Fragment blocks: skip during full render, only accessible via render_block()
        if node.fragment:
            return []

        block_name = node.name

        # An enclosing block must delegate to its selected stream variant.
        # Transforming append(block(...)) to yield block(...) would yield
        # the nested generator itself, skipping its output and diagnostics.
        self._block_has_nested_dispatch = True
        if self._streaming:
            # Determine the default block function suffix based on mode
            async_mode = getattr(self, "_async_mode", False)
            suffix = "_stream_async" if async_mode else "_stream"
            block_call = ast.Call(
                func=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_blocks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[
                        ast.Constant(value=block_name),
                        ast.Name(
                            id=f"_block_{block_name}{suffix}",
                            ctx=ast.Load(),
                        ),
                    ],
                    keywords=[],
                ),
                args=[
                    ast.Name(id="ctx", ctx=ast.Load()),
                    ast.Name(id="_blocks", ctx=ast.Load()),
                ],
                keywords=[],
            )
            stmts = self._yield_from_or_async_for(block_call)
            return self._wrap_block_condition(node, stmts)

        # StringBuilder mode: emit profiling instrumentation only when enabled.
        # When profiling is off, emit bare _append (no timing, no _acc check).

        def _make_block_append() -> ast.Expr:
            """Generate _append(_blocks.get('name', _block_name)(ctx, _blocks))."""
            return ast.Expr(
                value=ast.Call(
                    func=ast.Name(id="_append", ctx=ast.Load()),
                    args=[
                        ast.Call(
                            func=ast.Call(
                                func=ast.Attribute(
                                    value=ast.Name(id="_blocks", ctx=ast.Load()),
                                    attr="get",
                                    ctx=ast.Load(),
                                ),
                                args=[
                                    ast.Constant(value=block_name),
                                    ast.Name(id=f"_block_{block_name}", ctx=ast.Load()),
                                ],
                                keywords=[],
                            ),
                            args=[
                                ast.Name(id="ctx", ctx=ast.Load()),
                                ast.Name(id="_blocks", ctx=ast.Load()),
                            ],
                            keywords=[],
                        ),
                    ],
                    keywords=[],
                ),
            )

        # Check if the host compiler has profiling/capture enabled
        profiling = getattr(self, "_env", None) and self._env.enable_profiling
        capturing = getattr(self, "_env", None) and self._env.enable_capture

        # Helper: AST for the block call expression
        # _blocks.get('name', _block_name)(ctx, _blocks)
        def _block_call_expr() -> ast.Call:
            return ast.Call(
                func=ast.Call(
                    func=ast.Attribute(
                        value=ast.Name(id="_blocks", ctx=ast.Load()),
                        attr="get",
                        ctx=ast.Load(),
                    ),
                    args=[
                        ast.Constant(value=block_name),
                        ast.Name(id=f"_block_{block_name}", ctx=ast.Load()),
                    ],
                    keywords=[],
                ),
                args=[
                    ast.Name(id="ctx", ctx=ast.Load()),
                    ast.Name(id="_blocks", ctx=ast.Load()),
                ],
                keywords=[],
            )

        if profiling or capturing:
            # When profiling or capture is enabled, we store the block result
            # in a local so both hooks can access it without re-calling the block.
            #
            # Generated code (when both profiling and capture are active):
            #   if _acc is not None:
            #       _t0 = _perf_counter()
            #   _br = _blocks.get('name', _block_name)(ctx, _blocks)
            #   if _acc is not None:
            #       _acc.record_block('name', (_perf_counter() - _t0) * 1000)
            #   if _cap is not None:
            #       _cap._record('name', _br)
            #   _append(_br)

            inner_stmts: list[ast.stmt] = []

            # Profiling: start timer
            if profiling:
                inner_stmts.append(
                    ast.If(
                        test=ast.Compare(
                            left=ast.Name(id="_acc", ctx=ast.Load()),
                            ops=[ast.IsNot()],
                            comparators=[ast.Constant(value=None)],
                        ),
                        body=[
                            ast.Assign(
                                targets=[ast.Name(id="_t0", ctx=ast.Store())],
                                value=ast.Call(
                                    func=ast.Name(id="_perf_counter", ctx=ast.Load()),
                                    args=[],
                                    keywords=[],
                                ),
                            ),
                        ],
                        orelse=[],
                    )
                )

            # _br = _blocks.get('name', _block_name)(ctx, _blocks)
            inner_stmts.append(
                ast.Assign(
                    targets=[ast.Name(id="_br", ctx=ast.Store())],
                    value=_block_call_expr(),
                )
            )

            # Profiling: record timing
            if profiling:
                inner_stmts.append(
                    ast.If(
                        test=ast.Compare(
                            left=ast.Name(id="_acc", ctx=ast.Load()),
                            ops=[ast.IsNot()],
                            comparators=[ast.Constant(value=None)],
                        ),
                        body=[
                            ast.Expr(
                                value=ast.Call(
                                    func=ast.Attribute(
                                        value=ast.Name(id="_acc", ctx=ast.Load()),
                                        attr="record_block",
                                        ctx=ast.Load(),
                                    ),
                                    args=[
                                        ast.Constant(value=block_name),
                                        ast.BinOp(
                                            left=ast.BinOp(
                                                left=ast.Call(
                                                    func=ast.Name(
                                                        id="_perf_counter", ctx=ast.Load()
                                                    ),
                                                    args=[],
                                                    keywords=[],
                                                ),
                                                op=ast.Sub(),
                                                right=ast.Name(id="_t0", ctx=ast.Load()),
                                            ),
                                            op=ast.Mult(),
                                            right=ast.Constant(value=1000),
                                        ),
                                    ],
                                    keywords=[],
                                ),
                            ),
                        ],
                        orelse=[],
                    )
                )

            # Capture: record block output
            if capturing:
                inner_stmts.append(
                    ast.If(
                        test=ast.Compare(
                            left=ast.Name(id="_cap", ctx=ast.Load()),
                            ops=[ast.IsNot()],
                            comparators=[ast.Constant(value=None)],
                        ),
                        body=[
                            ast.Expr(
                                value=ast.Call(
                                    func=ast.Attribute(
                                        value=ast.Name(id="_cap", ctx=ast.Load()),
                                        attr="_record",
                                        ctx=ast.Load(),
                                    ),
                                    args=[
                                        ast.Constant(value=block_name),
                                        ast.Name(id="_br", ctx=ast.Load()),
                                    ],
                                    keywords=[],
                                ),
                            ),
                        ],
                        orelse=[],
                    )
                )

            # _append(_br)
            inner_stmts.append(
                ast.Expr(
                    value=ast.Call(
                        func=ast.Name(id="_append", ctx=ast.Load()),
                        args=[ast.Name(id="_br", ctx=ast.Load())],
                        keywords=[],
                    ),
                )
            )

            stmts: list[ast.stmt] = inner_stmts
        else:
            # No profiling or capture: bare block append, no overhead
            stmts: list[ast.stmt] = [_make_block_append()]

        return self._wrap_block_condition(node, stmts)

    def _wrap_block_condition(self, node: Block, stmts: list[ast.stmt]) -> list[ast.stmt]:
        """Wrap block statements in ``if <cond>:`` when a guard is present.

        If ``node.condition`` is None, returns *stmts* unchanged.
        """
        if node.condition is None:
            return stmts
        return [
            ast.If(
                test=self._compile_expr(node.condition),
                body=stmts,
                orelse=[],
            )
        ]

    def _compile_include(self, node: Include) -> list[ast.stmt]:
        """Compile {% include "template.html" [with context] %.

        StringBuilder: _append(_include(template_name, ctx))
        Streaming: yield from _include_stream(template_name, ctx)

        When with_context is true and there are active loop variables or
        scope-stack variables, generates a merged context dict so that
        loop variables (Python locals) and {% set %} variables (scope stack)
        are visible inside the included template.
        """
        template_expr = self._compile_expr(node.template)

        # Build args: (template_name, ctx if with_context else {}, ignore_missing)
        args: list[ast.expr] = [template_expr]

        if node.with_context:
            # Check if we have loop variables or scope-stack to propagate
            active_loop_vars = self._loop_vars.copy()
            if active_loop_vars:
                # Build merged context: {**ctx, **(_scope_stack[-1] if _scope_stack else {}), var=var, ...}
                # This makes loop variables and scope-stack vars visible to includes
                keys: list[ast.expr | None] = [
                    None,  # **ctx spread
                    None,  # **scope_stack spread
                ]
                values: list[ast.expr] = [
                    ast.Name(id="ctx", ctx=ast.Load()),
                    # _scope_stack[-1] if _scope_stack else {}
                    ast.IfExp(
                        test=ast.Name(id="_scope_stack", ctx=ast.Load()),
                        body=ast.Subscript(
                            value=ast.Name(id="_scope_stack", ctx=ast.Load()),
                            slice=ast.Constant(value=-1),
                            ctx=ast.Load(),
                        ),
                        orelse=ast.Dict(keys=[], values=[]),
                    ),
                ]
                # Add each loop variable: 'var_name': var_name
                for var_name in sorted(active_loop_vars):
                    keys.append(ast.Constant(value=var_name))
                    values.append(ast.Name(id=var_name, ctx=ast.Load()))

                args.append(ast.Dict(keys=keys, values=values))
            else:
                args.append(ast.Name(id="ctx", ctx=ast.Load()))
        else:
            args.append(ast.Dict(keys=[], values=[]))

        args.append(ast.Constant(value=node.ignore_missing))

        if self._streaming:
            # Async mode: async for _chunk in _include_stream_async(...)
            # Sync mode: yield from _include_stream(...)
            async_mode = getattr(self, "_async_mode", False)
            func_name = "_include_stream_async" if async_mode else "_include_stream"
            include_call = ast.Call(
                func=ast.Name(id=func_name, ctx=ast.Load()),
                args=args,
                keywords=[],
            )
            return self._yield_from_or_async_for(include_call)

        # _append(_include(template_name, ctx, ignore_missing))
        include_call = ast.Call(
            func=ast.Name(id="_include", ctx=ast.Load()),
            args=args,
            keywords=[],
        )
        return [
            ast.Expr(
                value=ast.Call(
                    func=ast.Name(id="_append", ctx=ast.Load()),
                    args=[include_call],
                    keywords=[],
                ),
            )
        ]

    def _compile_from_import(self, node: FromImport) -> list[ast.stmt]:
        """Compile {% from "template.html" import name1, name2 as alias %.

        Generates:
            _imported = _import_macros(template_name, with_context, ctx)
            ctx['name1'] = _imported['name1']
            ctx['alias'] = _imported['name2']
        """
        template_expr = self._compile_expr(node.template)

        stmts: list[ast.stmt] = []

        # _imported = _import_macros(template_name, with_context, ctx, [names])
        requested_names = [n for n, _ in node.names]
        names_arg = ast.List(
            elts=[ast.Constant(value=n) for n in requested_names],
            ctx=ast.Load(),
        )
        stmts.append(
            ast.Assign(
                targets=[ast.Name(id="_imported", ctx=ast.Store())],
                value=ast.Call(
                    func=ast.Name(id="_import_macros", ctx=ast.Load()),
                    args=[
                        template_expr,
                        ast.Constant(value=node.with_context),
                        ast.Name(id="ctx", ctx=ast.Load()),
                        names_arg,
                    ],
                    keywords=[],
                ),
            )
        )

        # ctx['name'] = _imported['name'] for each imported name
        for name, alias in node.names:
            target_name = alias or name
            stmts.append(
                ast.Assign(
                    targets=[
                        ast.Subscript(
                            value=ast.Name(id="ctx", ctx=ast.Load()),
                            slice=ast.Constant(value=target_name),
                            ctx=ast.Store(),
                        )
                    ],
                    value=ast.Subscript(
                        value=ast.Name(id="_imported", ctx=ast.Load()),
                        slice=ast.Constant(value=name),
                        ctx=ast.Load(),
                    ),
                )
            )

        return stmts

    def _compile_import(self, node: Import) -> list[ast.stmt]:
        """Compile {% import "template.html" as f %.

        Generates: ctx['f'] = _import_macros(template_name, with_context, ctx)
        """
        template_expr = self._compile_expr(node.template)

        return [
            ast.Assign(
                targets=[
                    ast.Subscript(
                        value=ast.Name(id="ctx", ctx=ast.Load()),
                        slice=ast.Constant(value=node.target),
                        ctx=ast.Store(),
                    )
                ],
                value=ast.Call(
                    func=ast.Name(id="_import_macros", ctx=ast.Load()),
                    args=[
                        template_expr,
                        ast.Constant(value=node.with_context),
                        ast.Name(id="ctx", ctx=ast.Load()),
                    ],
                    keywords=[],
                ),
            )
        ]
