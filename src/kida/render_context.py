"""Kida RenderContext — per-render state isolated from user context.

This module implements ContextVar-based render state management, replacing
the internal keys (_template, _line, _include_depth, _cached_blocks,
_cached_stats) that were previously injected into the user's ctx dict.

Benefits:
    - Clean user context (no internal key pollution)
    - No key collision risk (user can use _template as variable)
    - Centralized state management
    - Thread-safe via ContextVar
    - Async-safe (ContextVars propagate to asyncio.to_thread in Python 3.14)

RFC: kida-contextvar-patterns

"""

from __future__ import annotations

from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Iterator


# Coverage collection hook — when set (via CoverageCollector.start()),
# RenderContext.__setattr__ records line hits into this dict.
_coverage_data: ContextVar[dict[str, set[int]] | None] = ContextVar(
    "_coverage_data",
    default=None,
)


class _NullRenderContext:
    """Lightweight stub used when generated code runs outside a render context.

    Silently absorbs `_rc.line = N` assignments without raising.
    Provides safe no-op `component_stack` and `template_name` for
    generated def code that pushes/pops component stack frames.
    """

    __slots__ = (
        "component_call_line",
        "component_call_template",
        "component_stack",
        "line",
        "source",
        "template_name",
    )

    def __init__(self) -> None:
        self.line = 0
        self.component_stack: list[tuple[str, int, str]] = []
        self.template_name: str | None = None
        self.source: str | None = None
        self.component_call_template: str | None = None
        self.component_call_line: int | None = None


# Module-level singleton — used as fallback in generated code preambles.
NULL_RENDER_CONTEXT = _NullRenderContext()


@dataclass
class RenderContext:
    """Per-render state isolated from user context.

    Replaces the _template, _line, _include_depth, _cached_blocks, and
    _cached_stats keys that were previously injected into the user's ctx dict.

    Thread Safety:
        ContextVars are thread-local by design. Each thread/async task
        has its own RenderContext instance.

    Async Safety:
        ContextVars propagate correctly to asyncio.to_thread() in Python 3.14,
        so render_async() works without special handling.

    Attributes:
        template_name: Current template name for error messages
        filename: Source file path for error messages
        line: Current line number (updated during render by generated code)
        include_depth: Current include/embed depth (DoS protection)
        max_include_depth: Maximum allowed include depth
        cached_blocks: Site-scoped block cache (shared across includes)
        cached_block_names: Frozenset of cached block names for O(1) lookup
        cache_stats: Optional dict for cache hit/miss tracking
        template_stack: Stack of (template_name, line) for error traces

    Context Contracts:
        - ``ctx`` (render context): User-provided dict passed to ``render(**ctx)``.
          Framework keys (e.g. ``site``, ``page``) are documented by the framework.
        - ``_meta``: Framework metadata (HTMX, CSRF, etc.). See ``get_meta()``.
    """

    # Template identification (for error messages)
    template_name: str | None = None
    filename: str | None = None

    # Template source (for runtime error snippets)
    source: str | None = None

    # Current source position (updated during render by generated code)
    line: int = 0

    # Include/embed tracking (DoS protection).
    # 50 is deep enough for any real template hierarchy while catching
    # infinite recursion from circular includes early.
    include_depth: int = 0
    max_include_depth: int = 50

    # Extends chain depth (DoS protection).
    # 50 matches include depth; catches circular inheritance (A→B→A).
    extends_depth: int = 0
    max_extends_depth: int = 50

    # Template call stack for error traces (Feature 2.1: Rich Error Messages)
    # List of (template_name, line_number) showing the full include/extend chain
    template_stack: list[tuple[str, int]] = field(default_factory=list)

    # Component call stack for error traces (Sprint 1.3: Component Framework)
    # List of (template_name, line_number, def_name) showing the def call chain.
    # Pushed on def entry, popped on def exit. Shows "in card() called from page.html:14".
    component_stack: list[tuple[str, int, str]] = field(default_factory=list)

    # Optional call-site override used by imported macros. During an imported
    # def call, template_name/source switch to the defining template so errors
    # inside the def get the right source snippet, but the component stack frame
    # should still name the caller's template line.
    component_call_template: str | None = None
    component_call_line: int | None = None

    # Block caching (RFC: kida-template-introspection)
    cached_blocks: dict[str, str] = field(default_factory=dict)
    cached_block_names: frozenset[str] = field(default_factory=frozenset)
    cache_stats: dict[str, int] | None = None

    # Top-level {% def %} / {% region %} names declared by the current
    # template. Consulted by UndefinedError to swap the generic hint for
    # a more directed "did you declare {% region <name> %} at the top
    # level?" when a missing ctx name matches a known definition.
    declared_definitions: frozenset[str] = field(default_factory=frozenset)

    # Macro import stack (circular import detection for {% from X import y %})
    # Shared across child contexts; mutated during _import_macros
    import_stack: list[str] = field(default_factory=list)

    # Content stacks ({% push "name" %} / {% stack "name" %})
    # Shared across child contexts so pushes in included/extended templates
    # are visible to the stack emission point.
    _stacks: dict[str, list[str]] = field(default_factory=dict)

    # Provided values ({% provide key = expr %} / consume("key"))
    # Stack-based: inner {% provide %} shadows outer for same key.
    # Shared across child contexts so providers in parent templates
    # are visible to consumers in included/extended templates.
    _providers: dict[str, list[Any]] = field(default_factory=dict)

    # Framework metadata (for HTMX, CSRF, etc.)
    # Well-known keys: hx_request, hx_target, hx_trigger, hx_boosted, csrf_token.
    # Frameworks (e.g. Chirp) populate _meta; templates access via get_meta().
    _meta: dict[str, object] = field(default_factory=dict)

    # Per-render template lookup cache for include/extends/import.
    # Environment is an unhashable dataclass, so entries are keyed by
    # (id(environment), resolved template name) and store the environment
    # beside the template. Hits require ``cached_env is environment``.
    # Shared with child contexts so a loop of identical includes stats
    # and resolves once.
    _template_cache: dict[tuple[int, str], tuple[Any, Any]] = field(default_factory=dict)

    # Per-render cache of context-free macro imports. Same identity-checked
    # keying as ``_template_cache``. ``with context`` imports are never
    # stored here because their namespace depends on caller data.
    _import_cache: dict[tuple[int, str], tuple[Any, dict[str, Any]]] = field(default_factory=dict)

    # Per-render cache of inspect.signature results for non-Python
    # callables wrapped by MacroWrapper. Hashable callables are keyed by
    # the callable itself; values are (callable, accepts _outer_ctx) and
    # hits require identity. Python functions use the code-object cache
    # in render_helpers instead.
    _macro_sig_cache: dict[object, tuple[object, bool]] = field(default_factory=dict)

    # Per-render weakref handles for compiled defs. Built-in dicts cannot be
    # weakly referenced, so each defining context maps to a handle that defs
    # capture instead of the dict itself. Shared with child contexts.
    _def_ctx_handles: dict[int, tuple[dict[str, Any], Any]] = field(default_factory=dict)

    def get_meta(self, key: str, default: object = None) -> object:
        """Get framework-specific metadata.

        Used by frameworks (like Chirp) to pass request context into templates.
        Commonly used for:
        - HTMX headers: hx_request, hx_target, hx_trigger, hx_boosted
        - Security: csrf_token
        - User context: current_user, permissions

        Args:
            key: Metadata key
            default: Value to return if key not found

        Returns:
            Metadata value or default

        Example:
            # In Chirp framework:
            from kida.render_context import render_context

            with render_context() as ctx:
                # Set HTMX metadata from request headers
                ctx.set_meta("hx_request", request.headers.get("HX-Request") == "true")
                ctx.set_meta("hx_target", request.headers.get("HX-Target"))

                # Set CSRF token
                ctx.set_meta("csrf_token", session.csrf_token())

                html = template.render(**data)

            # In template:
            # {% if hx_request() %}...{% end %}
            # {{ csrf_token() }}
        """
        return self._meta.get(key, default)

    def set_meta(self, key: str, value: object) -> None:
        """Set framework-specific metadata.

        Args:
            key: Metadata key
            value: Metadata value

        Example:
            with render_context() as ctx:
                ctx.set_meta("hx_request", True)
                ctx.set_meta("csrf_token", "abc123")
                html = template.render()
        """
        self._meta[key] = value

    # --- Provide / Consume (render context for component state) ---

    def provide(self, key: str, value: Any) -> None:
        """Push a value onto the provider stack for *key*.

        Used by ``{% provide key = expr %}``. Stack-based so nested
        provides shadow outer ones for the same key.
        """
        self._providers.setdefault(key, []).append(value)

    def unprovide(self, key: str) -> None:
        """Pop the most recent value for *key* from the provider stack.

        Called in the ``finally`` block of compiled ``{% provide %}`` to
        guarantee cleanup even when the body raises.
        """
        stack = self._providers.get(key)
        if stack:
            stack.pop()
            if not stack:
                del self._providers[key]

    def consume(self, key: str, default: Any = None) -> Any:
        """Read the current value for *key* from the nearest provider.

        Returns *default* if no provider is active for *key*.
        Used by the ``consume()`` template function.
        """
        stack = self._providers.get(key)
        return stack[-1] if stack else default

    def check_include_depth(self, template_name: str) -> None:
        """Check if include depth limit exceeded.

        Args:
            template_name: Name of template being included

        Raises:
            TemplateRuntimeError: If depth >= max_include_depth
        """
        if self.include_depth >= self.max_include_depth:
            from kida.exceptions import TemplateRuntimeError

            raise TemplateRuntimeError(
                f"Maximum include depth exceeded ({self.max_include_depth}) "
                f"when including '{template_name}'",
                template_name=self.template_name,
                suggestion="Check for circular includes: A → B → A",
            )

    def check_extends_depth(self, template_name: str) -> None:
        """Check if extends chain depth limit exceeded.

        Args:
            template_name: Name of parent template being extended

        Raises:
            TemplateRuntimeError: If depth >= max_extends_depth
        """
        if self.extends_depth >= self.max_extends_depth:
            from kida.exceptions import TemplateRuntimeError

            raise TemplateRuntimeError(
                f"Maximum extends depth exceeded ({self.max_extends_depth}) "
                f"when extending '{template_name}'",
                template_name=self.template_name,
                suggestion="Check for circular inheritance: A extends B extends A",
            )

    def child_context(
        self,
        template_name: str | None = None,
        *,
        source: str | None = None,
    ) -> RenderContext:
        """Create child context for include/embed with incremented depth.

        Shares cached_blocks, cache_stats, and _meta with parent
        (they're document-wide). Child gets a copy of import_stack to avoid
        shared mutable state under parallel rendering.

        Args:
            template_name: Optional override for child template name
            source: Optional template source for error snippets in child

        Returns:
            New RenderContext with incremented include_depth and updated stack
        """
        # Build new stack with current location appended
        new_stack = self.template_stack.copy()
        if self.template_name and self.line > 0:
            new_stack.append((self.template_name, self.line))

        # Copy required for free-threading: each child has isolated import_stack
        import_stack = list(self.import_stack)

        return RenderContext(
            template_name=template_name or self.template_name,
            filename=self.filename,
            source=source,
            line=0,
            include_depth=self.include_depth + 1,
            max_include_depth=self.max_include_depth,
            extends_depth=self.extends_depth,
            max_extends_depth=self.max_extends_depth,
            cached_blocks=self.cached_blocks,
            cached_block_names=self.cached_block_names,
            cache_stats=self.cache_stats,
            import_stack=import_stack,
            _stacks=self._stacks,  # Share content stacks with child templates
            _providers=self._providers,  # Share provided values with child templates
            _meta=self._meta,  # Share metadata with child templates
            _template_cache=self._template_cache,
            _import_cache=self._import_cache,
            _macro_sig_cache=self._macro_sig_cache,
            _def_ctx_handles=self._def_ctx_handles,
            template_stack=new_stack,  # Pass stack to child
            component_stack=self.component_stack,  # Share component stack with child
            component_call_template=self.component_call_template,
            component_call_line=self.component_call_line,
            # declared_definitions is per-template; the include/extends path
            # overrides this on the child context once the child template
            # has been resolved (see Template._render_scaffold and
            # render_helpers._prepare_child_context).
        )

    def child_context_for_extends(
        self,
        parent_name: str,
        *,
        source: str | None = None,
    ) -> RenderContext:
        """Create child context for extends with incremented extends_depth.

        Used when rendering a parent template from {% extends %}.
        Shares cached_blocks, cache_stats, etc. Does not increment include_depth.

        Args:
            parent_name: Name of parent template being extended
            source: Optional template source for error snippets in parent
        """
        new_stack = self.template_stack.copy()
        if self.template_name and self.line > 0:
            new_stack.append((self.template_name, self.line))

        # Copy required for free-threading: each extends level has isolated import_stack
        return RenderContext(
            template_name=parent_name,
            filename=self.filename,
            source=source,
            line=0,
            include_depth=self.include_depth,
            max_include_depth=self.max_include_depth,
            extends_depth=self.extends_depth + 1,
            max_extends_depth=self.max_extends_depth,
            cached_blocks=self.cached_blocks,
            cached_block_names=self.cached_block_names,
            cache_stats=self.cache_stats,
            import_stack=list(self.import_stack),
            _stacks=self._stacks,  # Share content stacks with parent templates
            _providers=self._providers,  # Share provided values with parent templates
            _meta=self._meta,
            _template_cache=self._template_cache,
            _import_cache=self._import_cache,
            _macro_sig_cache=self._macro_sig_cache,
            _def_ctx_handles=self._def_ctx_handles,
            template_stack=new_stack,
            component_stack=self.component_stack,  # Share component stack with parent
            component_call_template=self.component_call_template,
            component_call_line=self.component_call_line,
        )


# Module-level ContextVar
_render_context: ContextVar[RenderContext | None] = ContextVar(
    "render_context",
    default=None,
)


def get_render_context() -> RenderContext | None:
    """Get current render context (None if not in render).

    Returns:
        Current RenderContext or None if not in a render call
    """
    return _render_context.get()


def get_render_context_required() -> RenderContext:
    """Get current render context, raise if not in render.

    Used by generated code for line tracking.

    Returns:
        Current RenderContext

    Raises:
        RuntimeError: If not in a render context
    """
    ctx = _render_context.get()
    if ctx is None:
        from kida.exceptions import ErrorCode, TemplateRuntimeError

        raise TemplateRuntimeError(
            "Not in a render context",
            code=ErrorCode.NOT_IN_RENDER_CONTEXT,
            suggestion="This operation requires an active render. "
            "Call it inside template.render() or template.render_block().",
        )
    return ctx


def make_render_context(
    template_name: str | None = None,
    filename: str | None = None,
    source: str | None = None,
    cached_blocks: dict[str, str] | None = None,
    cache_stats: dict[str, int] | None = None,
    parent_meta: dict[str, object] | None = None,
    max_extends_depth: int = 50,
    max_include_depth: int = 50,
) -> RenderContext:
    """Construct and return a RenderContext from the given parameters.

    Shared by render_context() and async_render_context(). Does NOT touch
    the ContextVar — callers are responsible for set/reset.

    Args:
        template_name: Template name for error messages
        filename: Source file path for error messages
        source: Template source for runtime error snippets
        cached_blocks: Site-scoped block cache
        cache_stats: Optional dict for cache hit/miss tracking
        parent_meta: Metadata from parent context to inherit (for framework integration)
        max_extends_depth: Maximum extends nesting depth
        max_include_depth: Maximum include nesting depth

    Returns:
        A fully-initialised RenderContext (not yet set as current).
    """
    return RenderContext(
        template_name=template_name,
        filename=filename,
        source=source,
        cached_blocks=cached_blocks or {},
        cached_block_names=frozenset(cached_blocks.keys()) if cached_blocks else frozenset(),
        cache_stats=cache_stats,
        max_extends_depth=max_extends_depth,
        max_include_depth=max_include_depth,
        _meta=parent_meta.copy() if parent_meta else {},  # Inherit parent metadata
    )


@contextmanager
def render_context(
    template_name: str | None = None,
    filename: str | None = None,
    source: str | None = None,
    cached_blocks: dict[str, str] | None = None,
    cache_stats: dict[str, int] | None = None,
    parent_meta: dict[str, object] | None = None,
    max_extends_depth: int = 50,
    max_include_depth: int = 50,
) -> Iterator[RenderContext]:
    """Context manager for render-scoped state.

    Creates a new RenderContext and sets it as the current context for
    the duration of the with block. Automatically restores the previous
    context when exiting.

    Args:
        template_name: Template name for error messages
        filename: Source file path for error messages
        source: Template source for runtime error snippets
        cached_blocks: Site-scoped block cache
        cache_stats: Optional dict for cache hit/miss tracking
        parent_meta: Metadata from parent context to inherit (for framework integration)

    Yields:
        The new RenderContext

    Example:
        with render_context(template_name="page.html") as ctx:
            html = template._render_func(user_ctx, blocks)
            # ctx.line updated during render for error tracking

        # Framework integration (inherit metadata):
        with render_context() as ctx:
            ctx.set_meta("hx_request", True)
            # When template.render() is called, it inherits this metadata
            html = template.render(user=user)
    """
    ctx = make_render_context(
        template_name=template_name,
        filename=filename,
        source=source,
        cached_blocks=cached_blocks,
        cache_stats=cache_stats,
        parent_meta=parent_meta,
        max_extends_depth=max_extends_depth,
        max_include_depth=max_include_depth,
    )
    token: Token[RenderContext | None] = _render_context.set(ctx)
    try:
        yield ctx
    finally:
        _render_context.reset(token)


@asynccontextmanager
async def async_render_context(
    template_name: str | None = None,
    filename: str | None = None,
    source: str | None = None,
    cached_blocks: dict[str, str] | None = None,
    cache_stats: dict[str, int] | None = None,
    parent_meta: dict[str, object] | None = None,
    max_extends_depth: int = 50,
    max_include_depth: int = 50,
) -> AsyncIterator[RenderContext]:
    """Async context manager for render-scoped state.

    Identical to render_context() but for use with ``async with``.
    ContextVar reset is synchronous — the async wrapper is structural only.

    Part of RFC: rfc-async-rendering.

    Args:
        template_name: Template name for error messages
        filename: Source file path for error messages
        source: Template source for runtime error snippets
        cached_blocks: Site-scoped block cache
        cache_stats: Optional dict for cache hit/miss tracking
        parent_meta: Metadata from parent context to inherit (for framework integration)

    Yields:
        The new RenderContext
    """
    ctx = make_render_context(
        template_name=template_name,
        filename=filename,
        source=source,
        cached_blocks=cached_blocks,
        cache_stats=cache_stats,
        parent_meta=parent_meta,
        max_extends_depth=max_extends_depth,
        max_include_depth=max_include_depth,
    )
    token: Token[RenderContext | None] = _render_context.set(ctx)
    try:
        yield ctx
    finally:
        _render_context.reset(token)


def set_render_context(ctx: RenderContext) -> Token[RenderContext | None]:
    """Set a RenderContext and return the reset token.

    Low-level function for cases where the context manager isn't suitable
    (e.g., nested include/embed calls that need to restore context manually).

    Args:
        ctx: The RenderContext to set

    Returns:
        Token for resetting to previous context via _render_context.reset()
    """
    return _render_context.set(ctx)


def reset_render_context(token: Token[RenderContext | None]) -> None:
    """Reset render context using a token from set_render_context.

    Args:
        token: Token returned from set_render_context()
    """
    _render_context.reset(token)


def get_coverage_data() -> dict[str, set[int]] | None:
    """Return the hit map installed by ``set_coverage_data``, or None.

    ``CoverageCollector`` reads this from its ``RenderContext`` line hook.
    Storage stays the private ContextVar ``_coverage_data``.
    """
    return _coverage_data.get(None)


def set_coverage_data(
    data: dict[str, set[int]],
) -> Token[dict[str, set[int]] | None]:
    """Install ``data`` as the coverage hit map for this context.

    Returns the token ``reset_coverage_data`` uses to restore the previous map.
    ``CoverageCollector.start`` is the caller; the ContextVar name and object
    stay ``_coverage_data``.
    """
    return _coverage_data.set(data)


def reset_coverage_data(token: Token[dict[str, set[int]] | None]) -> None:
    """Restore the coverage hit map selected before ``set_coverage_data``.

    Args:
        token: Token returned from ``set_coverage_data``.
    """
    _coverage_data.reset(token)
