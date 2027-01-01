"""Render helper factories for Template namespace.

Extracted from core.py to reduce Template.__init__ size and improve
testability. Each factory takes env_ref and returns a closure used by
compiled template code.
"""

from __future__ import annotations

import inspect
import re
import types
import weakref
from contextlib import contextmanager
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any, final

import kida.render_stats as _render_stats_mod
from kida.render_context import get_render_context, reset_render_context, set_render_context
from kida.render_stats import get_render_stats
from kida.template.cached_blocks import CachedBlocksDict
from kida.template.error_enhancement import enhance_template_error
from kida.template.helpers import UNDEFINED

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Callable, Iterator

    from kida.environment import Environment
    from kida.render_context import RenderContext
    from kida.template.types import BlocksDict


_TTL_DURATION_RE = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([smhdSMHD]?)\s*$")

# Code objects outlive the function objects compiled templates recreate on
# every render. Weak keys drop entries when a discarded template releases
# its code. The boolean is a pure property of the code object.
_code_outer_ctx_cache: weakref.WeakKeyDictionary[types.CodeType, bool] = weakref.WeakKeyDictionary()


def _coerce_ttl_seconds(ttl: object) -> float | None:
    """Convert template ttl argument to seconds.

    Supports numeric values (seconds) and compact duration strings:
    - "30" / "30s" -> 30
    - "5m" -> 300
    - "2h" -> 7200
    - "1d" -> 86400

    Returns None for invalid values, negative values, or when ttl is None.
    """
    if ttl is None:
        return None

    if isinstance(ttl, bool):
        return None

    if isinstance(ttl, int | float):
        ttl_seconds = float(ttl)
        return ttl_seconds if ttl_seconds >= 0 else None

    text = str(ttl)
    match = _TTL_DURATION_RE.match(text)
    if match is None:
        return None

    value = float(match.group(1))
    if value < 0:
        return None

    unit = match.group(2).lower()
    multiplier = 1.0
    if unit == "m":
        multiplier = 60.0
    elif unit == "h":
        multiplier = 3600.0
    elif unit == "d":
        multiplier = 86400.0

    return value * multiplier


def _wrap_blocks_if_cached(
    blocks: BlocksDict | dict[str, Any],
    render_ctx: RenderContext,
) -> dict[str, Any] | CachedBlocksDict:
    """Wrap blocks with CachedBlocksDict if render context has cached blocks."""
    if (
        not render_ctx.cached_blocks
        or isinstance(blocks, CachedBlocksDict)
        or not render_ctx.cached_block_names
    ):
        return blocks
    return CachedBlocksDict(
        blocks,
        render_ctx.cached_blocks,
        render_ctx.cached_block_names,
        stats=render_ctx.cache_stats,
    )


def _sync_chunks_in_context(chunks: Iterator[str], rc: RenderContext) -> Iterator[str]:
    """Adapt a sync stream for a nested async render."""
    while True:
        token = set_render_context(rc)
        try:
            chunk = next(chunks)
        except StopIteration:
            return
        finally:
            reset_render_context(token)
        yield chunk


async def _stream_in_context(chunks: AsyncIterator[str], rc: RenderContext) -> AsyncIterator[str]:
    """Keep the context token local to each advance of a nested generator.

    On early close, asyncio may finalize suspended generators in another task.
    A token created in the caller's context cannot be reset by that task.
    """
    while True:
        token = set_render_context(rc)
        try:
            chunk = await anext(chunks)
        except StopAsyncIteration:
            return
        finally:
            reset_render_context(token)
        yield chunk


@dataclass(frozen=True, slots=True)
class BlockSource:
    """Source of a compiled block or setup function, independent of its caller."""

    name: str | None
    filename: str | None
    source: str | None
    definitions: frozenset[str]

    def context(self, rc: RenderContext) -> RenderContext:
        # Use a distinct source position without incrementing include depth
        # or copying the document's provider, import and component stacks.
        return replace(
            rc,
            template_name=self.name,
            filename=self.filename,
            source=self.source,
            line=0,
            declared_definitions=self.definitions,
        )

    @contextmanager
    def activate(self, rc: RenderContext) -> Iterator[None]:
        token = set_render_context(self.context(rc))
        try:
            yield
        finally:
            reset_render_context(token)

    def bind(self, fn: Callable[..., Any]) -> Callable[..., Any]:
        """Keep the defining source active through iteration, including awaits."""
        if inspect.isasyncgenfunction(fn):

            async def async_stream(*args: Any) -> AsyncIterator[str]:
                rc = get_render_context()
                chunks = fn(*args)
                if rc is not None and rc.template_name != self.name:
                    chunks = _stream_in_context(chunks, self.context(rc))
                async for chunk in chunks:
                    yield chunk

            return async_stream

        if inspect.isgeneratorfunction(fn):

            def stream(*args: Any) -> Iterator[str]:
                rc = get_render_context()
                if rc is None or rc.template_name == self.name:
                    yield from fn(*args)
                else:
                    with self.activate(rc):
                        yield from fn(*args)

            return stream

        def sync(*args: Any) -> Any:
            rc = get_render_context()
            if rc is None or rc.template_name == self.name:
                return fn(*args)
            with self.activate(rc):
                return fn(*args)

        return sync


@final
@dataclass(frozen=True, slots=True)
class MacroWrapper:
    """Callable wrapper for imported macros with source attribution metadata.

    Used for error attribution: template_stack, template_name, and source
    are set on render_ctx before calling the macro. The _kida_source_*
    attributes are available for future error enhancement (e.g. source snippets).

    Injects _defining_namespace as _outer_ctx so macros see their defining
    template's namespace (e.g. tag_list when article_card calls it).
    """

    _fn: Callable[..., object]
    _defining_namespace: dict[str, Any]
    _kida_source_template: str
    _kida_source_file: str | None
    _source: str | None
    _kida_macro_name: str | None
    _needs_outer_ctx: bool = False

    def __call__(self, *args: object, **kwargs: object) -> object:
        from kida.render_context import get_render_context_required

        render_ctx = get_render_context_required()
        caller_name = render_ctx.template_name
        caller_line = render_ctx.line
        render_ctx.template_stack.append((caller_name or "<template>", caller_line))
        prev_name = render_ctx.template_name
        prev_line = render_ctx.line
        prev_source = render_ctx.source
        prev_component_call_template = render_ctx.component_call_template
        prev_component_call_line = render_ctx.component_call_line
        render_ctx.template_name = self._kida_source_template
        render_ctx.line = 0
        render_ctx.source = self._source
        render_ctx.component_call_template = caller_name
        render_ctx.component_call_line = caller_line
        if self._needs_outer_ctx:
            kwargs_to_use = {**kwargs, "_outer_ctx": self._defining_namespace}
        else:
            kwargs_to_use = kwargs
        try:
            return self._fn(*args, **kwargs_to_use)
        finally:
            render_ctx.template_stack.pop()
            render_ctx.template_name = prev_name
            render_ctx.line = prev_line
            render_ctx.source = prev_source
            render_ctx.component_call_template = prev_component_call_template
            render_ctx.component_call_line = prev_component_call_line

    def __iter__(self) -> Iterator[object]:
        """Raise helpful error when a macro is used in a for loop.

        This commonly happens when a macro and context variable share the same
        name (e.g. route_tabs). The macro shadows the variable, so {% for x in
        route_tabs %} iterates over the macro instead of the intended list.
        """
        name = self._kida_macro_name or "macro"
        raise TypeError(
            f"Cannot iterate over macro '{name}'. "
            "A macro may be shadowing a template variable with the same name. "
            "Consider renaming the macro (e.g. render_route_tabs) to avoid collisions."
        )


def _inspect_macro_needs_outer_ctx(macro_fn: Callable[..., object]) -> bool:
    """Return whether *macro_fn* accepts ``_outer_ctx``."""
    try:
        sig = inspect.signature(macro_fn)
        return "_outer_ctx" in sig.parameters
    except ValueError, TypeError:
        # Some builtins and extension callables do not expose signatures.
        # They remain callable; only optional _outer_ctx injection is skipped.
        return False


def _code_needs_outer_ctx(code: types.CodeType) -> bool:
    """Return whether *code* has a named ``_outer_ctx`` parameter.

    ``**kwargs`` alone does not count: ``inspect.signature`` does not list
    ``_outer_ctx`` for a var-keyword parameter, and injecting it would
    change calls that currently leave ``**kwargs`` untouched.
    """
    try:
        return _code_outer_ctx_cache[code]
    except KeyError:
        pass
    param_names = code.co_varnames[: code.co_argcount + code.co_kwonlyargcount]
    # Read the var-keyword flag so the probe sees the full Python signature
    # shape. Injection still requires the named parameter.
    _accepts_var_keywords = bool(code.co_flags & inspect.CO_VARKEYWORDS)
    needs_outer_ctx = "_outer_ctx" in param_names
    _code_outer_ctx_cache[code] = needs_outer_ctx
    return needs_outer_ctx


def _macro_sig_cache_get(cache: dict[object, tuple[object, bool]], macro_fn: object) -> bool | None:
    """Return a cached signature flag when *macro_fn* is the same object."""
    try:
        entry = cache.get(macro_fn)
    except TypeError:
        # Unhashable callables cannot be dict keys; inspect without caching.
        return None
    if entry is None:
        return None
    cached_fn, needs_outer_ctx = entry
    if cached_fn is macro_fn:
        return needs_outer_ctx
    return None


def _macro_sig_cache_set(
    cache: dict[object, tuple[object, bool]],
    macro_fn: object,
    needs_outer_ctx: bool,
) -> None:
    """Store a signature flag keyed by the callable when it is hashable."""
    try:
        cache[macro_fn] = (macro_fn, needs_outer_ctx)
    except TypeError:
        return


def _macro_needs_outer_ctx(macro_fn: Callable[..., object]) -> bool:
    """Return whether *macro_fn* accepts ``_outer_ctx``.

    Already-wrapped macros reuse ``MacroWrapper._needs_outer_ctx``. Python
    functions are probed from the code object, which is stable across
    renders. ``inspect.signature`` runs only for non-Python callables.
    """
    if isinstance(macro_fn, MacroWrapper):
        return macro_fn._needs_outer_ctx
    code = getattr(macro_fn, "__code__", None)
    if isinstance(code, types.CodeType):
        return _code_needs_outer_ctx(code)
    render_ctx = get_render_context()
    cache = getattr(render_ctx, "_macro_sig_cache", None) if render_ctx is not None else None
    if cache is not None:
        cached = _macro_sig_cache_get(cache, macro_fn)
        if cached is not None:
            return cached
    needs_outer_ctx = _inspect_macro_needs_outer_ctx(macro_fn)
    if cache is not None:
        _macro_sig_cache_set(cache, macro_fn, needs_outer_ctx)
    return needs_outer_ctx


def _cached_template(render_ctx: RenderContext, env: object, name: str) -> Any:
    """Return a per-render cached template when the environment identity matches."""
    entry = render_ctx._template_cache.get((id(env), name))
    if entry is None:
        return None
    cached_env, tmpl = entry
    if cached_env is env:
        return tmpl
    return None


def _store_cached_template(render_ctx: RenderContext, env: object, name: str, tmpl: Any) -> None:
    """Remember *tmpl* for this environment and name for the rest of the render."""
    render_ctx._template_cache[(id(env), name)] = (env, tmpl)


def _cached_import(render_ctx: RenderContext, env: object, name: str) -> dict[str, Any] | None:
    """Return a per-render cached import namespace when identity matches."""
    entry = render_ctx._import_cache.get((id(env), name))
    if entry is None:
        return None
    cached_env, payload = entry
    if cached_env is env:
        return payload
    return None


def _store_cached_import(
    render_ctx: RenderContext,
    env: object,
    name: str,
    payload: dict[str, Any],
) -> None:
    """Remember a context-free import namespace for the rest of the render."""
    render_ctx._import_cache[(id(env), name)] = (env, payload)


def _make_macro_wrapper(
    macro_fn: Callable[..., object],
    source_template: str,
    source_file: str | None,
    source: str | None = None,
    macro_name: str | None = None,
    defining_namespace: dict[str, Any] | None = None,
) -> MacroWrapper:
    """Wrap imported macro to push/pop template_stack for error attribution."""
    # Pre-compute whether _outer_ctx injection is needed (avoids inspect.signature per call)
    needs_outer_ctx = _macro_needs_outer_ctx(macro_fn)
    render_ctx = get_render_context()
    if render_ctx is not None:
        stats = get_render_stats() if _render_stats_mod.collectors_active else None
        if stats is not None:
            stats.macro_wrappers_built += 1
    return MacroWrapper(
        _fn=macro_fn,
        _defining_namespace=defining_namespace or {},
        _kida_source_template=source_template,
        _kida_source_file=source_file,
        _source=source,
        _kida_macro_name=macro_name,
        _needs_outer_ctx=needs_outer_ctx,
    )


def _should_wrap_imported(key: str, val: object, globals_map: dict[str, Any]) -> bool:
    """Wrap template callables, leaving environment globals and types alone."""
    return callable(val) and not isinstance(val, type) and globals_map.get(key) is not val


def _require_imported_macros(
    namespace: dict[str, Any],
    names: list[str] | None,
    template_name: str,
    caller_name: str | None,
) -> None:
    """Raise MACRO_NOT_FOUND when a named import is missing or not callable."""
    if names is None:
        return
    from kida.exceptions import ErrorCode, TemplateRuntimeError

    for name in names:
        val = namespace.get(name, UNDEFINED)
        if val is UNDEFINED or not callable(val):
            raise TemplateRuntimeError(
                f"Macro '{name}' not found in template '{template_name}'",
                template_name=caller_name,
                code=ErrorCode.MACRO_NOT_FOUND,
                suggestion=(
                    "Check the imported template defines this macro. Verify name and import path."
                ),
            )


def _wrap_imported_namespace(
    defining_namespace: dict[str, Any],
    names: list[str] | None,
    template_name: str,
    source_file: str | None,
    macro_source: str | None,
    globals_map: dict[str, Any],
    wrapped: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Wrap requested imported callables, reusing wrappers already built this render."""
    if wrapped is None:
        wrapped = {}
    exports: Any = defining_namespace if names is None else names
    for key in exports:
        if key in wrapped:
            continue
        val = defining_namespace[key]
        if _should_wrap_imported(key, val, globals_map):
            wrapped[key] = _make_macro_wrapper(
                val,
                template_name,
                source_file,
                macro_source,
                macro_name=key,
                defining_namespace=defining_namespace,
            )
    return wrapped


def _materialize_cached_import(
    cached: dict[str, Any],
    names: list[str] | None,
    template_name: str,
    globals_map: dict[str, Any],
    caller_name: str | None,
) -> dict[str, Any]:
    """Rebuild an import namespace from the per-render cache."""
    namespace = cached["namespace"]
    _require_imported_macros(namespace, names, template_name, caller_name)
    wrapped = _wrap_imported_namespace(
        namespace,
        names,
        template_name,
        cached["source_file"],
        cached["macro_source"],
        globals_map,
        wrapped=cached["wrapped"],
    )
    exported = dict(namespace)
    exported.update(wrapped)
    return exported


def make_render_helpers(
    env_ref: Callable[[], Environment | None],
    defining_name: str | None = None,
) -> dict[str, Any]:
    """Create all render helpers for a Template namespace.

    Args:
        env_ref: WeakRef to Environment (callable returning Environment or None)
        defining_name: Template containing the statement. Inherited blocks and
            fragment setup can run in a different template's render context.

    Returns:
        Dict with _include, _extends, _include_stream, _extends_stream,
        _include_stream_async, _extends_stream_async, _import_macros,
        _cache_get, _cache_set.
    """
    from kida.exceptions import (
        ErrorCode,
        TemplateError,
        TemplateNotFoundError,
        TemplateRuntimeError,
        TemplateSyntaxError,
    )
    from kida.render_accumulator import get_accumulator
    from kida.render_context import get_render_context_required
    from kida.utils.template_keys import resolve_template_name

    def _resolve_env(template_name: str) -> Environment:
        _env = env_ref()
        if _env is None:
            raise TemplateRuntimeError(
                f"Environment has been garbage collected while including '{template_name}'",
                template_name=template_name,
                code=ErrorCode.ENV_GARBAGE_COLLECTED,
                suggestion="Keep a reference to the Environment for the lifetime of its templates.",
            )
        return _env

    def _prepare_child_context(
        template_name: str,
        *,
        for_extends: bool,
    ):
        """Shared setup for include/extends variants.

        Resolves ``./`` / ``../`` against the calling template, then
        performs depth check, accumulator recording (includes only),
        environment resolution, and child context creation.

        Returns:
            A child context and template. The caller activates the context
            for the duration of each render or async generator advance.
        """
        render_ctx = get_render_context_required()
        caller = defining_name or render_ctx.template_name
        tag = "extends" if for_extends else "include"
        try:
            resolved = resolve_template_name(template_name, caller=caller)
        except TemplateNotFoundError as e:
            if caller:
                loc = f"{caller}:{render_ctx.line}" if render_ctx.line else caller
                raise TemplateNotFoundError(
                    f"{e} (referenced by {{% {tag} %}} in {loc})",
                ) from e
            raise
        if for_extends:
            render_ctx.check_extends_depth(resolved)
        else:
            render_ctx.check_include_depth(resolved)
            stats = get_render_stats() if _render_stats_mod.collectors_active else None
            if stats is not None:
                stats.includes_resolved += 1
            acc = get_accumulator()
            if acc is not None:
                acc.record_include(resolved)
        _env = _resolve_env(resolved)
        tmpl = _cached_template(render_ctx, _env, resolved)
        if tmpl is None:
            try:
                tmpl = _env.get_template(resolved)
            except TemplateNotFoundError as e:
                # Enrich with caller context so users know which template triggered it
                if caller:
                    loc = f"{caller}:{render_ctx.line}" if render_ctx.line else caller
                    raise TemplateNotFoundError(
                        f"{e} (referenced by {{% {tag} %}} in {loc})",
                    ) from e
                raise
            _store_cached_template(render_ctx, _env, resolved, tmpl)
        if for_extends:
            child_ctx = render_ctx.child_context_for_extends(resolved, source=tmpl._source)
        else:
            child_ctx = render_ctx.child_context(resolved, source=tmpl._source)
        # declared_definitions is per-template; override the inherited blank
        # set so UndefinedError raised inside the child uses the right names.
        child_ctx.declared_definitions = tmpl._declared_definitions
        return child_ctx, tmpl

    def _include(
        template_name: str,
        context: dict[str, Any],
        ignore_missing: bool = False,
        *,
        blocks: dict[str, Any] | None = None,
    ) -> str:
        caller_name = get_render_context_required().template_name
        try:
            child_ctx, included = _prepare_child_context(template_name, for_extends=False)
            token = set_render_context(child_ctx)
            try:
                if included.is_async:
                    raise TemplateRuntimeError(
                        f"Sync template '{caller_name}' cannot include "
                        f"async template '{template_name}'. Use render_stream_async() "
                        f"to render templates with async includes.",
                        template_name=caller_name,
                    )
                try:
                    if blocks is not None and included._render_func is not None:
                        stats = get_render_stats() if _render_stats_mod.collectors_active else None
                        if stats is not None:
                            stats.templates_executed += 1
                        result: str = included._render_func(context, blocks)
                        return result
                    if included._render_func is not None:
                        stats = get_render_stats() if _render_stats_mod.collectors_active else None
                        if stats is not None:
                            stats.templates_executed += 1
                        result = included._render_func(context, None)
                        return str(result) if result is not None else ""
                    return str(included.render(**context))
                except TemplateError:
                    raise
                except Exception as e:
                    raise enhance_template_error(e, child_ctx, included._source) from e
            finally:
                reset_render_context(token)
        except TemplateError as e:
            if ignore_missing and isinstance(e, TemplateNotFoundError):
                return ""
            raise

    def _extends(template_name: str, context: dict[str, Any], blocks: BlocksDict) -> str:
        child_ctx, parent = _prepare_child_context(template_name, for_extends=True)
        token = set_render_context(child_ctx)
        try:
            if parent._render_func is None:
                raise TemplateRuntimeError(
                    f"Template '{template_name}' not properly compiled: "
                    f"_render_func is None. Check for syntax errors in the template.",
                    template_name=template_name,
                    code=ErrorCode.NOT_COMPILED,
                    suggestion="Ensure the template was compiled via env.get_template() or env.from_string().",
                )
            blocks_to_use = _wrap_blocks_if_cached(blocks, child_ctx)
            stats = get_render_stats() if _render_stats_mod.collectors_active else None
            if stats is not None:
                stats.templates_executed += 1
            result: str = parent._render_func(context, blocks_to_use)
            return result
        finally:
            reset_render_context(token)

    def _include_stream(
        template_name: str,
        context: dict[str, Any],
        ignore_missing: bool = False,
        *,
        blocks: dict[str, Any] | None = None,
    ) -> Iterator[str]:
        try:
            child_ctx, included = _prepare_child_context(template_name, for_extends=False)
            token = set_render_context(child_ctx)
            try:
                stream_func = included._namespace.get("render_stream")
                if stream_func is not None:
                    stats = get_render_stats() if _render_stats_mod.collectors_active else None
                    if stats is not None:
                        stats.templates_executed += 1
                    if blocks is not None:
                        yield from stream_func(context, blocks)
                    else:
                        yield from stream_func(context, None)
                else:
                    yield included.render(**context)
            finally:
                reset_render_context(token)
        except TemplateNotFoundError, TemplateSyntaxError, TemplateRuntimeError:
            if ignore_missing:
                return
            raise

    def _extends_stream(
        template_name: str, context: dict[str, Any], blocks: dict[str, Any]
    ) -> Iterator[str]:
        child_ctx, parent = _prepare_child_context(template_name, for_extends=True)
        token = set_render_context(child_ctx)
        try:
            stream_func = parent._namespace.get("render_stream")
            if stream_func is None:
                raise TemplateRuntimeError(
                    f"Template '{template_name}' not properly compiled: render_stream is None.",
                    template_name=template_name,
                    code=ErrorCode.NOT_COMPILED,
                    suggestion="Ensure the template was compiled with streaming support.",
                )
            blocks_to_use = _wrap_blocks_if_cached(blocks, child_ctx)
            stats = get_render_stats() if _render_stats_mod.collectors_active else None
            if stats is not None:
                stats.templates_executed += 1
            yield from stream_func(context, blocks_to_use)
        finally:
            reset_render_context(token)

    async def _include_stream_async(
        template_name: str,
        context: dict[str, Any],
        ignore_missing: bool = False,
        *,
        blocks: dict[str, Any] | None = None,
    ) -> AsyncIterator[str]:
        try:
            child_ctx, included = _prepare_child_context(template_name, for_extends=False)
            async_func = included._namespace.get("render_stream_async")
            if async_func is not None:
                stats = get_render_stats() if _render_stats_mod.collectors_active else None
                if stats is not None:
                    stats.templates_executed += 1
                async for chunk in _stream_in_context(async_func(context, blocks), child_ctx):
                    yield chunk
            else:
                sync_func = included._namespace.get("render_stream")
                if sync_func is not None:
                    stats = get_render_stats() if _render_stats_mod.collectors_active else None
                    if stats is not None:
                        stats.templates_executed += 1
                    for chunk in _sync_chunks_in_context(sync_func(context, blocks), child_ctx):
                        yield chunk
                else:
                    yield included.render(**context)
        except TemplateNotFoundError, TemplateSyntaxError, TemplateRuntimeError:
            if ignore_missing:
                return
            raise

    async def _extends_stream_async(
        template_name: str, context: dict[str, Any], blocks: dict[str, Any]
    ) -> AsyncIterator[str]:
        child_ctx, parent = _prepare_child_context(template_name, for_extends=True)
        blocks_to_use = _wrap_blocks_if_cached(blocks, child_ctx)
        async_func = parent._namespace.get("render_stream_async")
        if async_func is not None:
            stats = get_render_stats() if _render_stats_mod.collectors_active else None
            if stats is not None:
                stats.templates_executed += 1
            async for chunk in _stream_in_context(async_func(context, blocks_to_use), child_ctx):
                yield chunk
        else:
            sync_func = parent._namespace.get("render_stream")
            if sync_func is None:
                raise TemplateRuntimeError(
                    f"Template '{template_name}' not properly compiled: render_stream is None.",
                    template_name=template_name,
                    code=ErrorCode.NOT_COMPILED,
                    suggestion="Ensure the template was compiled with streaming support.",
                )
            stats = get_render_stats() if _render_stats_mod.collectors_active else None
            if stats is not None:
                stats.templates_executed += 1
            for chunk in _sync_chunks_in_context(sync_func(context, blocks_to_use), child_ctx):
                yield chunk

    def _import_macros(
        template_name: str,
        with_context: bool,
        context: dict[str, Any],
        names: list[str] | None = None,
    ) -> dict[str, Any]:
        render_ctx = get_render_context_required()
        caller = defining_name or render_ctx.template_name
        try:
            template_name = resolve_template_name(template_name, caller=caller)
        except TemplateNotFoundError as e:
            if caller:
                loc = f"{caller}:{render_ctx.line}" if render_ctx.line else caller
                raise TemplateNotFoundError(
                    f"{e} (referenced by {{% from ... import ... %}} in {loc})",
                ) from e
            raise
        _env = env_ref()
        if _env is None:
            raise TemplateRuntimeError(
                f"Environment has been garbage collected while importing '{template_name}'",
                template_name=template_name,
                code=ErrorCode.ENV_GARBAGE_COLLECTED,
                suggestion="Keep a reference to the Environment for the lifetime of its templates.",
            )
        if template_name in render_ctx.import_stack:
            chain = " → ".join([*render_ctx.import_stack, template_name])
            raise TemplateRuntimeError(
                f"Circular import detected: '{template_name}' imports itself (via {chain})",
                template_name=render_ctx.template_name,
                code=ErrorCode.CIRCULAR_IMPORT,
            )
        globals_map = _env.get_filtered_globals()
        stats = get_render_stats() if _render_stats_mod.collectors_active else None
        if stats is not None:
            stats.imports_requested += 1
        if not with_context:
            cached = _cached_import(render_ctx, _env, template_name)
            if cached is not None:
                stats = get_render_stats() if _render_stats_mod.collectors_active else None
                if stats is not None:
                    stats.imports_cached += 1
                render_ctx.check_include_depth(template_name)
                return _materialize_cached_import(
                    cached,
                    names,
                    template_name,
                    globals_map,
                    render_ctx.template_name,
                )
        render_ctx.import_stack.append(template_name)
        try:
            imported = _cached_template(render_ctx, _env, template_name)
            if imported is None:
                imported = _env.get_template(template_name)
                _store_cached_template(render_ctx, _env, template_name, imported)
            child_ctx = render_ctx.child_context(template_name, source=imported._source)
            token = set_render_context(child_ctx)
            try:
                if imported._render_func is None:
                    raise TemplateRuntimeError(
                        f"Template '{template_name}' not properly compiled: "
                        f"_render_func is None. Check for syntax errors in the template.",
                        template_name=template_name,
                        code=ErrorCode.NOT_COMPILED,
                        suggestion="Ensure the template was compiled via env.get_template() or env.from_string().",
                    )
                import_ctx = dict(globals_map)
                if with_context:
                    import_ctx.update(context)
                stats = get_render_stats() if _render_stats_mod.collectors_active else None
                if stats is not None:
                    stats.templates_executed += 1
                imported._render_func(import_ctx, None)
                _require_imported_macros(import_ctx, names, template_name, render_ctx.template_name)
                source_file = imported._filename if imported else None
                macro_source = imported._source if imported else None
                # Snapshot namespace before wrapping so macros see their siblings
                defining_namespace = dict(import_ctx)
                wrapped = _wrap_imported_namespace(
                    defining_namespace,
                    names,
                    template_name,
                    source_file,
                    macro_source,
                    globals_map,
                )
                import_ctx.update(wrapped)
                if not with_context:
                    _store_cached_import(
                        render_ctx,
                        _env,
                        template_name,
                        {
                            "namespace": defining_namespace,
                            "wrapped": wrapped,
                            "source_file": source_file,
                            "macro_source": macro_source,
                        },
                    )
                return import_ctx
            finally:
                reset_render_context(token)
        finally:
            render_ctx.import_stack.pop()

    def _cache_get(key: str) -> str | None:
        _env = env_ref()
        if _env is None:
            return None
        return _env._fragment_cache.get(key)

    def _cache_set(key: str, value: str, ttl: object = None) -> str:
        _env = env_ref()
        if _env is None:
            return value
        ttl_seconds = _coerce_ttl_seconds(ttl)
        return _env._fragment_cache.get_or_set(key, lambda: value, ttl=ttl_seconds)

    return {
        "_include": _include,
        "_extends": _extends,
        "_include_stream": _include_stream,
        "_extends_stream": _extends_stream,
        "_include_stream_async": _include_stream_async,
        "_extends_stream_async": _extends_stream_async,
        "_import_macros": _import_macros,
        "_cache_get": _cache_get,
        "_cache_set": _cache_set,
    }
