"""Core Environment class for Kida template system.

The Environment is the central hub for template configuration, compilation,
and caching. It manages loaders, filters, tests, and global variables.

Thread-Safety:
- Immutable configuration after construction
- Copy-on-write for filters/tests/globals (no locking)
- LRU caches use RLock; _template_hashes, _analysis_cache, _structure_manifest_cache
  are protected by _cache_lock for concurrent get_template/get_template_structure
- Safe for concurrent get_template(), render(), and get_template_structure() calls

Example:
    >>> from kida import Environment, FileSystemLoader
    >>> env = Environment(
    ...     loader=FileSystemLoader("templates/"),
    ...     autoescape=True,
    ... )
    >>> env.get_template("page.html").render(page=page)

"""

from __future__ import annotations

import json
import logging
import threading
import time
import weakref
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Literal

from kida.environment.filters import DEFAULT_FILTERS
from kida.environment.loaders import ChoiceLoader, FileSystemLoader, file_stamp
from kida.environment.protocols import validate_filter, validate_loader, validate_test
from kida.environment.registry import FilterRegistry
from kida.environment.tests import DEFAULT_TESTS
from kida.exceptions import (
    TemplateError,
    TemplateNotFoundError,
    TemplateSyntaxError,
)
from kida.lexer import Lexer, LexerConfig, LexerError
from kida.observability import (
    compile_logging_enabled,
    log_cache,
    log_compile,
)
from kida.template import Template
from kida.template.introspection import metadata_chain, overlay_metadata
from kida.utils.lru_cache import LRUCache
from kida.utils.safe_ops import (
    DEFAULT_MAX_INT_BITS,
    DEFAULT_MAX_SEQUENCE_SIZE,
    fold_limits,
    guard_size_filters,
    make_arithmetic_guards,
    validate_limit,
)
from kida.utils.template_keys import normalize_template_name, resolve_template_name


def _identity_gettext(message: str) -> str:
    """Default gettext: return message unchanged."""
    return message


# Same function object. ``{% trans %}`` folding compares it with ``is``.
identity_gettext = _identity_gettext


def _identity_ngettext(singular: str, plural: str, n: int) -> str:
    """Default ngettext: select form by count."""
    return singular if n == 1 else plural


def _consume_global(key: str, default: Any = None) -> Any:
    """Template global: read a value from the nearest {% provide %} ancestor."""
    from kida.render_context import get_render_context

    rc = get_render_context()
    if rc is None:
        return default
    return rc.consume(key, default)


def _format_call_validation_parts(issue: Any) -> list[str]:
    """Format the individual problems in a component call validation result."""
    parts: list[str] = []
    if issue.unknown_params:
        parts.append(f"unknown params: {', '.join(issue.unknown_params)}")
    if issue.missing_required:
        parts.append(f"missing required: {', '.join(issue.missing_required)}")
    if issue.duplicate_params:
        parts.append(f"duplicate params: {', '.join(issue.duplicate_params)}")
    return parts


def _component_call_warning(issue: Any, template_name: str | None) -> Any:
    """Build a structured warning for a component call validation issue."""
    from kida.exceptions import ErrorCode, TemplateWarning

    parts = _format_call_validation_parts(issue)
    return TemplateWarning(
        code=ErrorCode.COMPONENT_CALL_SIGNATURE,
        message=f"Call to '{issue.def_name}' has invalid arguments: {'; '.join(parts)}",
        template_name=template_name,
        lineno=issue.lineno,
        suggestion="Check the component's {% def %} signature and rename, add, or remove arguments.",
    )


def _emit_template_warnings(template_warnings: list[Any]) -> None:
    """Emit structured template warnings through Python's warning surface."""
    if not template_warnings:
        return
    import warnings as warnings_module

    from kida.exceptions import (
        ComponentWarning,
        ErrorCode,
        KidaWarning,
        MigrationWarning,
        PrecedenceWarning,
    )

    warning_categories = {
        ErrorCode.BLOCK_NOT_IN_PARENT: KidaWarning,
        ErrorCode.DUPLICATE_TEMPLATE_IMPORT: KidaWarning,
        ErrorCode.WITH_CONTEXT_IMPORT: KidaWarning,
        ErrorCode.COMPONENT_CALL_SIGNATURE: ComponentWarning,
        ErrorCode.COMPONENT_DUPLICATE_DEFINITION: ComponentWarning,
        ErrorCode.JINJA2_SET_SCOPING: MigrationWarning,
    }
    for template_warning in template_warnings:
        category = warning_categories.get(template_warning.code, PrecedenceWarning)
        warnings_module.warn(template_warning.format_message(), category, stacklevel=3)


def _iter_nodes(root: Any) -> Any:
    """Yield AST nodes depth-first without depending on a visitor class."""
    yield root
    iter_child_nodes = getattr(root, "iter_child_nodes", None)
    if iter_child_nodes is None:
        return
    for child in iter_child_nodes():
        yield from _iter_nodes(child)


def _canonicalize_template_name(name: str) -> str:
    """Normalize a precompile root name, including a leading ``./``."""
    import posixpath

    stripped = name.strip().replace("\\", "/")
    if stripped.startswith("./") and ".." not in stripped.split("/"):
        normalized = posixpath.normpath(stripped)
        if normalized in {"", "."} or normalized.startswith("../"):
            raise TemplateNotFoundError(f"Relative path '{name}' does not name a template.")
        return normalized
    return resolve_template_name(name)


def _static_template_dependencies(
    ast: object, caller: str, *, extends_only: bool = False
) -> list[str]:
    """Return statically named include, extends, import, and embed targets."""
    from kida.nodes.expressions import Const
    from kida.nodes.structure import Embed, Extends, FromImport, Import, Include

    names: list[str] = []
    seen: set[str] = set()
    for node in _iter_nodes(ast):
        if not isinstance(node, (Include, Extends, Import, FromImport, Embed)):
            continue
        if extends_only and not isinstance(node, Extends):
            continue
        template = node.template
        if not isinstance(template, Const) or not isinstance(template.value, str):
            continue
        try:
            resolved = resolve_template_name(template.value, caller=caller)
        except TemplateNotFoundError:
            continue
        if resolved not in seen:
            seen.add(resolved)
            names.append(resolved)
    return names


if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

    from kida.analysis.metadata import TemplateMetadata, TemplateStructureManifest
    from kida.bytecode_cache import BytecodeCache, PrecompileReport
    from kida.environment.loaders import FileProbe, FileStamp
    from kida.environment.protocols import Loader
    from kida.environment.terminal import TerminalCaps
    from kida.extensions import Extension
    from kida.nodes import Template as TemplateNode


# Default cache limits
#
# Rationale:
#   - TEMPLATE_CACHE: A typical site has 50-200 templates (pages, partials,
#     includes).  400 gives ~2x headroom for sites with many partials.
#   - FRAGMENT_CACHE: Fragments are smaller and more numerous (per-page
#     cached blocks).  1000 covers aggressive block-level caching.
#   - FRAGMENT_TTL: 5 minutes balances freshness against cache hit rate for
#     development hot-reload; production sites can raise this.


DEFAULT_TEMPLATE_CACHE_SIZE = 400
DEFAULT_FRAGMENT_CACHE_SIZE = 1000
DEFAULT_FRAGMENT_TTL = 300.0  # seconds
logger = logging.getLogger(__name__)


# One inheritance walk only. Never publish probes on an environment or template.
type _FileProbes = dict[str, tuple[object, Template, FileProbe]]


@dataclass(frozen=True, slots=True)
class _StructureEntry:
    """A report and the exact compiled revisions it describes, without pinning them."""

    manifest: TemplateStructureManifest
    revisions: tuple[weakref.ref[Template], ...]
    # The public manifest is frozen but its block_hashes dict can still be edited.
    hashes: MappingProxyType[str, str]
    direct_lookup: bool


@dataclass
class Environment:
    """Central configuration and template management hub.

    The Environment holds all template engine settings and provides the primary
    API for loading and rendering templates. It manages three key concerns:

    1. **Template Loading**: Via configurable loaders (filesystem, dict, etc.)
    2. **Compilation Settings**: Autoescape, strict undefined handling
    3. **Runtime Context**: Filters, tests, and global variables

    Attributes:
        loader: Template source provider (FileSystemLoader, DictLoader, etc.)
        autoescape: HTML auto-escaping. True, False, callable(name) → bool,
            or a string: "terminal" (enable, ANSI-aware mode), "true" (enable),
            or "false" (disable). Any other string raises ValueError.
        auto_reload: Check template modification times (default: True)
        strict_none: Fail early on None comparisons during sorting (default: False)
        cache_size: Maximum compiled templates to cache (default: 400)
        fragment_cache_size: Maximum `{% cache %}` fragment entries (default: 1000)
        fragment_ttl: Fragment cache TTL in seconds (default: 300.0)
        duplicate_definitions: What to do when one template binds the same component
            name twice: "error" (default, K-CMP-003 compile error naming both sites),
            "warn" (template warning, last binding wins) or "ignore" (old behavior)
        bytecode_cache: Persistent bytecode cache configuration:
            - None (default): Auto-enabled for FileSystemLoader
            - False: Explicitly disabled
            - BytecodeCache instance: Custom cache directory
        globals: Variables available in all templates (includes Python builtins)

    Thread-Safety:
        Read and render operations are safe for concurrent use after startup:
        - Treat public configuration attributes as startup-only state
        - `add_filter()`, `add_test()`, `add_global()` publish copy-on-write
          snapshots for readers; applications must serialize competing writers
        - `get_template()` and related cache state use internal RLocks
        - `render()` uses per-call local and ContextVar state

    Strict Mode:
        Undefined variables raise `UndefinedError` instead of returning empty
        string. Catches typos and missing context variables at render time.

            >>> env = Environment()
            >>> env.from_string("{{ typo_var }}").render()
        UndefinedError: Undefined variable 'typo_var' in <template>:1

            >>> env.from_string("{{ optional | default('N/A') }}").render()
            'N/A'

    Caching:
        Three cache layers for optimal performance:
        - **Bytecode cache** (disk): Persistent compiled bytecode via marshal.
          Auto-enabled for FileSystemLoader in `__pycache__/kida/`.
          Current cold-start gain is modest (~7-8% median in
          `benchmarks/benchmark_cold_start.py`); most startup time is import
          cost, so lazy imports or pre-compilation are required for larger
          improvements.
        - **Template cache** (memory): Compiled Template objects (keyed by name)
        - **Fragment cache** (memory): `{% cache key %}` block outputs

            >>> env.cache_info()
        {'template': {'size': 5, 'max_size': 400, 'hits': 100, 'misses': 5},
             'fragment': {'size': 12, 'max_size': 1000, 'hits': 50, 'misses': 12},
             'bytecode': {'file_count': 10, 'total_bytes': 45000}}

    Example:
            >>> from kida import Environment, FileSystemLoader
            >>> env = Environment(
            ...     loader=FileSystemLoader(["templates/", "shared/"]),
            ...     autoescape=True,
            ...     cache_size=100,
            ... )
            >>> env.add_filter("money", lambda x: f"${x:,.2f}")
            >>> env.get_template("invoice.html").render(total=1234.56)

    """

    # Configuration
    loader: Loader | None = None
    autoescape: bool | str | Callable[[str | None], bool] = True
    auto_reload: bool = True
    strict_none: bool = False  # When True, sorting with None values raises detailed errors
    strict_undefined: bool = True  # When True, missing attribute access raises UndefinedError
    jinja2_compat_warnings: bool = (
        True  # Warn when a nested {% set %} shadows an outer {% let %}/{% export %} binding
        # (the Jinja2 scoping trap). Set False to silence; or filter MigrationWarning
        # via warnings.filterwarnings.
    )
    strict_warnings: bool = False  # When True, K-WARN-* findings raise TemplateSyntaxError

    # Template Introspection (RFC: kida-template-introspection)
    # True (default): Preserve AST, enable block_metadata()/depends_on()
    # False: Discard AST after compilation, save ~2x memory per template
    preserve_ast: bool = True

    # Cache configuration
    cache_size: int = DEFAULT_TEMPLATE_CACHE_SIZE
    fragment_cache_size: int = DEFAULT_FRAGMENT_CACHE_SIZE
    fragment_ttl: float = DEFAULT_FRAGMENT_TTL

    # Bytecode cache for persistent template caching
    # - None (default): Auto-detect from loader (enabled for FileSystemLoader)
    # - False: Explicitly disabled
    # - BytecodeCache instance: User-provided cache
    bytecode_cache: BytecodeCache | bool | None = None

    # Namespace aliases for template paths (RFC: relative-template-resolution)
    # Maps alias names to root-relative paths. References like
    # ``@components/card.html`` resolve to ``{root}/card.html`` before loader
    # lookup. Aliases resolve BEFORE relative paths — the two modes are
    # orthogonal (``@components/./foo`` is not supported).
    #
    # Example:
    #   Environment(
    #       loader=FileSystemLoader("templates/"),
    #       template_aliases={"components": "ui/components", "layouts": "ui/layouts"},
    #   )
    #   env.get_template("@components/card.html")  # → "ui/components/card.html"
    template_aliases: dict[str, str] | None = None

    # Static context for partial evaluation (RFC: partial-evaluation)
    # Values known at compile time.  When set, expressions that depend only
    # on these values are evaluated during compilation and replaced with
    # constants in the bytecode.  This enables near-``str.format()`` speed
    # for static regions (e.g. site.title, config.base_url).
    #
    # Applied automatically to all templates loaded via ``get_template()``.
    # ``from_string()`` accepts its own ``static_context`` kwarg which takes
    # precedence if provided.
    static_context: dict[str, Any] | None = None

    # Resolved bytecode cache (set in __post_init__)
    _bytecode_cache: BytecodeCache | None = field(init=False, default=None)

    # Lexer settings
    block_start: str = "{%"
    block_end: str = "%}"
    variable_start: str = "{{"
    variable_end: str = "}}"
    comment_start: str = "{#"
    comment_end: str = "#}"
    trim_blocks: bool = False
    lstrip_blocks: bool = False

    # Resource limits (DoS protection)
    # Configurable for deployments with deep template hierarchies
    max_extends_depth: int = 50  # Maximum {% extends %} chain depth
    max_include_depth: int = 50  # Maximum {% include %}/{% embed %} depth

    # Arithmetic size guards (DoS protection). `**`, `*`, `+`/`~` and `range()`
    # raise SizeLimitError before building a value past these limits, whether the
    # operands are literals or arrive through the render context. None turns a
    # limit off. Read when a template is compiled: set them when you create the
    # Environment, or call clear_cache() after changing them.
    max_int_bits: int | None = DEFAULT_MAX_INT_BITS  # Widest integer a template may build
    max_sequence_size: int | None = DEFAULT_MAX_SEQUENCE_SIZE  # Longest str/list/range

    # Call-site validation (RFC: typed-def-parameters)
    # When True, validate {% call %} and {{ func() }} sites against {% def %}
    # signatures at compile time. Reports warnings for unknown params, missing
    # required params, and duplicate kwargs.
    validate_calls: bool = False

    # Profiling instrumentation (RFC: kida-contextvar-patterns)
    # When True, compiled templates include profiling hooks (_record_filter,
    # _record_macro, block timing) and call _get_accumulator() per function.
    # When False (default), all profiling AST is stripped at compile time —
    # zero ContextVar.get() calls, zero None checks per filter/block/macro.
    # Note: profiled_render() only collects data for templates compiled with
    # enable_profiling=True.
    enable_profiling: bool = False

    # Content capture instrumentation (RFC: render-capture)
    # When True, compiled templates include capture hooks that record block
    # content into a RenderCapture when captured_render() is active.
    # When False (default), all capture AST is stripped at compile time —
    # zero ContextVar.get() calls, zero None checks per block.
    # Note: captured_render() only collects data for templates compiled with
    # enable_capture=True.
    enable_capture: bool = False

    # F-string optimization (RFC: fstring-code-generation)
    # When True, consecutive output nodes are coalesced into single f-string appends
    fstring_coalescing: bool = True

    # User-defined pure filters (extends built-in set for f-string coalescing)
    # Filters in this set are assumed to have no side effects and can be coalesced
    pure_filters: set[str] = field(default_factory=set)

    # Component inlining (Phase 1.3: Compiler Intelligence)
    # When True, small {% def %} calls with all-constant arguments are expanded
    # inline at compile time during partial evaluation. Eliminates function call
    # overhead and enables further f-string coalescing of the inlined output.
    inline_components: bool = False

    # i18n optimization (RFC: i18n)
    # When True, {% trans %} blocks with no variables and no plural form are
    # compiled to direct string appends — but only when the identity gettext is
    # still installed at compile time. If real translations are later installed,
    # templates compiled under identity gettext keep the optimized path; re-compile
    # to pick up the new translations.
    optimize_translations: bool = False

    # HTMX integration (Feature 1.1: HTMX Context Detection)
    # When True (default), registers HTMX helper globals:
    #   - hx_request(), hx_target(), hx_trigger(), hx_boosted()
    #   - csrf_token()
    # Disable if you're not using HTMX or want to register manually
    enable_htmx_helpers: bool = True

    # Extensions (plugin architecture)
    # List of Extension subclasses (not instances) to register.
    # Each class is instantiated with this Environment on __post_init__.
    extensions: list[type] = field(default_factory=list)

    # Terminal mode overrides (only used when autoescape="terminal")
    terminal_color: str | None = None  # Override: "none", "basic", "256", "truecolor"
    terminal_width: int | None = None  # Override terminal width
    terminal_unicode: bool | None = None  # Override Unicode support
    ambiguous_width: int | None = None  # Override: 1 (narrow) or 2 (wide) for ambiguous chars

    # Globals (available in all templates)
    # Includes Python builtins commonly used in templates
    globals: dict[str, Any] = field(
        default_factory=lambda: {
            "range": range,
            "dict": dict,
            "list": list,
            "set": set,
            "tuple": tuple,
            "len": len,
            "str": str,
            "int": int,
            "float": float,
            "bool": bool,
            "abs": abs,
            "min": min,
            "max": max,
            "sum": sum,
            "sorted": sorted,
            "reversed": reversed,
            "enumerate": enumerate,
            "zip": zip,
            "map": map,
            "filter": filter,
            "consume": _consume_global,
        }
    )

    # Filters and tests (copy-on-write)
    _filters: dict[str, Callable[..., Any]] = field(default_factory=lambda: DEFAULT_FILTERS.copy())
    _tests: dict[str, Callable[..., bool]] = field(default_factory=lambda: DEFAULT_TESTS.copy())
    # Appended last so positional Environment(...) calls keep their meaning.
    # What to do when one template binds the same component name twice
    # ({% def %} twice, a def plus an import, or imports from two templates).
    # "error" (default) raises TemplateSyntaxError naming both sites;
    # "warn" records a K-CMP-003 template warning; "ignore" keeps the old
    # silent last-binding-wins behavior.
    duplicate_definitions: Literal["error", "warn", "ignore"] = "error"

    # Template cache (LRU with size limit)
    _cache: LRUCache[str, Template] = field(init=False)
    _fragment_cache: LRUCache[str, str] = field(init=False)
    # Source hashes for cache invalidation (template_name -> source_hash)
    _template_hashes: dict[str, str] = field(init=False, default_factory=dict)
    # Compare the entire file stamp and size before skipping a source hash.
    _template_mtimes: dict[str, FileStamp] = field(init=False, default_factory=dict)
    _template_sizes: dict[str, int] = field(init=False, default_factory=dict)
    # name -> {imported template name: the Template object this one was checked against}
    _template_deps: dict[str, dict[str, Any]] = field(init=False, default_factory=dict)
    _stale_check_stack: set[str] = field(init=False, default_factory=set, repr=False)
    # Templates whose imported signatures are being collected right now. Two templates
    # that import each other would otherwise compile each other forever.
    _collecting_imports: set[str] = field(init=False, default_factory=set, repr=False)
    # A name can outlive its loaded template. Do not retain evicted templates.
    _analysis_cache: dict[str, tuple[weakref.ref[Template], TemplateMetadata]] = field(
        init=False, default_factory=dict
    )
    _structure_manifest_cache: dict[str, _StructureEntry] = field(
        init=False,
        default_factory=dict,
    )
    _cache_lock: threading.RLock = field(init=False, default_factory=threading.RLock)
    _terminal_caps: TerminalCaps | None = field(init=False, default=None, repr=False)
    # Instantiated extensions and their tag/compiler registrations
    _extension_instances: list[Any] = field(init=False, default_factory=list)
    _extension_tags: dict[str, Any] = field(
        init=False, default_factory=dict
    )  # tag_name -> Extension
    _extension_compilers: dict[str, Any] = field(
        init=False, default_factory=dict
    )  # node_type -> Extension
    _extension_end_keywords: frozenset[str] = field(init=False, default_factory=frozenset)
    # Cached globals filtered to exclude UNDEFINED values (lazily populated)
    _filtered_globals: dict[str, Any] | None = field(init=False, default=None, repr=False)
    _filtered_globals_source: dict[str, Any] | None = field(init=False, default=None, repr=False)

    def __setattr__(self, name: str, value: Any) -> None:
        # Registration only. The name compare stays off the render path;
        # signature inspection runs when a loader is configured.
        if name == "loader" and value is not None:
            validate_loader(value)
        object.__setattr__(self, name, value)

    def __post_init__(self) -> None:
        """Initialize derived configuration."""
        validate_limit("max_int_bits", self.max_int_bits)
        validate_limit("max_sequence_size", self.max_sequence_size)
        if self.max_sequence_size is not None:
            self._install_size_guards(self.max_sequence_size)
        self._lexer_config = LexerConfig(
            block_start=self.block_start,
            block_end=self.block_end,
            variable_start=self.variable_start,
            variable_end=self.variable_end,
            comment_start=self.comment_start,
            comment_end=self.comment_end,
            trim_blocks=self.trim_blocks,
            lstrip_blocks=self.lstrip_blocks,
        )

        # Initialize LRU caches (uses kida.utils.lru_cache.LRUCache)
        self._cache: LRUCache[str, Template] = LRUCache(
            maxsize=self.cache_size,
            name="kida_template",
        )
        self._fragment_cache: LRUCache[str, str] = LRUCache(
            maxsize=self.fragment_cache_size,
            ttl=self.fragment_ttl,
            name="kida_fragment",
        )

        # Resolve bytecode cache
        self._bytecode_cache = self._resolve_bytecode_cache()

        # Per-source dedup for the from_string(no-name) bytecode-cache-bypass
        # warning. Keyed by bytecode_cache.hash_source(source) so the same
        # source warns once per Environment even if the caller rebuilds the
        # string each call.
        self._from_string_warned: set[str] = set()

        # Register HTMX helper globals (Feature 1.1)
        if self.enable_htmx_helpers:
            from kida.environment.globals import HTMX_GLOBALS

            self.globals.update(HTMX_GLOBALS)

        # Validate and normalize string autoescape modes eagerly (not at first compile)
        if isinstance(self.autoescape, str):
            mode = self.autoescape.strip().lower()
            if mode not in {"true", "false", "terminal", "markdown"}:
                msg = (
                    f"Unknown autoescape mode: {self.autoescape!r}. "
                    f"Valid modes: True, False, 'terminal', 'markdown', or a callable."
                )
                raise ValueError(msg)
            # Store normalized form so downstream comparisons work
            object.__setattr__(self, "autoescape", mode)

        # Terminal mode initialization
        if self.autoescape == "terminal":
            from kida.environment.terminal import _init_terminal_mode

            self._terminal_caps = _init_terminal_mode(
                self,
                self.terminal_color,
                self.terminal_width,
                self.terminal_unicode,
                self.ambiguous_width,
            )
        elif self.autoescape == "markdown":
            from kida.environment.markdown import _init_markdown_mode

            _init_markdown_mode(self)

        # Extension initialization
        if self.extensions:
            self._init_extensions()

        # i18n defaults: identity functions when no translations installed
        if "_" not in self.globals:
            self.globals["_"] = _identity_gettext
            self.globals["_n"] = _identity_ngettext
        self._gettext = self.globals.get("_", _identity_gettext)
        self._ngettext = self.globals.get("_n", _identity_ngettext)

    def _install_size_guards(self, max_size: int) -> None:
        """Swap the stock `range` global and size-taking filters for guarded versions."""
        if self.globals.get("range") is range:
            self.globals["range"] = make_arithmetic_guards(
                self.max_int_bits, self.max_sequence_size
            ).range
        guard_size_filters(self._filters, DEFAULT_FILTERS, max_size)

    def _init_extensions(self) -> None:
        """Initialize registered extensions."""

        import re

        from kida.exceptions import ErrorCode

        tag_map: dict[str, Extension] = {}
        compiler_map: dict[str, Extension] = {}
        end_kw: set[str] = set()
        diagnostic_namespaces: dict[str, str] = {}
        reserved_namespaces = {code.value.split("-")[1] for code in ErrorCode}

        for ext_cls in self.extensions:
            ext = ext_cls(self)
            self._extension_instances.append(ext)

            namespace = ext.diagnostic_namespace
            if namespace is not None:
                if (
                    not isinstance(namespace, str)
                    or re.fullmatch(r"[A-Z][A-Z0-9]{1,11}", namespace) is None
                ):
                    raise ValueError(
                        f"Extension {type(ext).__name__} diagnostic_namespace must be "
                        "2-12 uppercase ASCII letters or digits, starting with a letter"
                    )
                if namespace in reserved_namespaces:
                    raise ValueError(
                        f"Extension {type(ext).__name__} diagnostic namespace "
                        f"{namespace!r} is reserved by Kida"
                    )
                owner = diagnostic_namespaces.get(namespace)
                if owner is not None:
                    raise ValueError(
                        f"Extension diagnostic namespace {namespace!r} is already owned by "
                        f"{owner}; {type(ext).__name__} must choose a unique namespace"
                    )
                diagnostic_namespaces[namespace] = type(ext).__name__

            # Register filters, tests, globals
            owner = type(ext).__name__
            for name, func in ext.get_filters().items():
                validate_filter(name, func, owner=owner)
                self._filters[name] = func
            for name, func in ext.get_tests().items():
                validate_test(name, func, owner=owner)
                self._tests[name] = func
            self.globals.update(ext.get_globals())

            # Register tags (parser dispatch: tag name → extension)
            for tag in ext.tags:
                tag_map[tag] = ext
            end_kw.update(ext.end_keywords)

            # Register node types (compiler dispatch: node type name → extension)
            for node_type_name in ext.node_types:
                compiler_map[node_type_name] = ext

        self._extension_tags = tag_map
        self._extension_compilers = compiler_map
        self._extension_end_keywords = frozenset(end_kw)

    def _collect_imported_def_metadata(
        self, ast: TemplateNode, current_name: str | None
    ) -> dict[str, Any]:
        """Return visible imported component definitions for static validation.

        Only literal ``{% from "template" import name [as alias] %}`` imports
        are resolved. Dynamic imports and templates that fail to load are
        skipped so validation remains conservative.
        """
        imported: dict[str, Any] = {}
        if current_name is not None:
            self._collecting_imports.add(current_name)
        try:
            self._collect_imported_defs_into(ast, current_name, imported)
        finally:
            if current_name is not None:
                self._collecting_imports.discard(current_name)
        return imported

    def _collect_imported_defs_into(
        self, ast: TemplateNode, current_name: str | None, imported: dict[str, Any]
    ) -> None:
        from kida.nodes import Const, FromImport

        for node in _iter_nodes(ast):
            if not isinstance(node, FromImport):
                continue
            if not isinstance(node.template, Const) or not isinstance(node.template.value, str):
                continue
            template_name = node.template.value
            if current_name is not None and template_name == current_name:
                continue
            if template_name in self._collecting_imports:
                continue  # circular import: its signatures are not known yet
            try:
                template = self.get_template(template_name)
            except TemplateError as exc:
                logger.debug(
                    "Skipping component validation metadata for %s imported by %s: %s",
                    template_name,
                    current_name,
                    exc,
                )
                continue
            meta = template.def_metadata()
            for original, alias in node.names:
                def_meta = meta.get(original)
                if def_meta is not None:
                    imported[alias or original] = def_meta

    def _import_source_label(self, source: str | None, caller: str | None) -> str:
        """Name an imported template, with the file the loader resolves it to when known."""
        if source is None or source == "<dynamic>":
            return "a dynamically named template"
        try:
            resolved = resolve_template_name(source, caller=caller)
        except TemplateNotFoundError:
            return f"'{source}'"
        filename: str | None = None
        loader = self.loader
        if loader is not None:
            try:
                resolver = getattr(loader, "resolve_filename", None)
                filename = (
                    resolver(resolved) if resolver is not None else loader.get_source(resolved)[1]
                )
            except TemplateError:
                filename = None
        return f"'{resolved}' ({filename})" if filename else f"'{resolved}'"

    def _check_duplicate_definitions(
        self,
        ast: TemplateNode,
        name: str | None,
        filename: str | None,
        source: str | None,
    ) -> list[Any]:
        """Report component names this template binds twice, per duplicate_definitions."""
        mode = self.duplicate_definitions
        if mode == "ignore":
            return []
        if mode not in ("error", "warn"):
            raise ValueError(
                f"duplicate_definitions must be 'error', 'warn' or 'ignore', got {mode!r}"
            )
        from kida.environment.duplicate_definitions import (
            DefinitionSite,
            find_duplicate_definitions,
        )
        from kida.exceptions import ErrorCode, TemplateSyntaxError, TemplateWarning

        duplicates = find_duplicate_definitions(ast)
        if not duplicates:
            return []

        where = filename or name or "<template>"

        def label(site: DefinitionSite) -> str:
            if site.kind == "from-import":
                source_label = self._import_source_label(site.source, name)
                return f"imported from {source_label} at line {site.lineno}"
            if site.kind == "import":
                source_label = self._import_source_label(site.source, name)
                return f"imported as a module from {source_label} at line {site.lineno}"
            return site.describe()

        results: list[Any] = []
        for dup in duplicates:
            message = (
                f"Component '{dup.name}' is bound twice in {where}: "
                f"{label(dup.first)}, then {label(dup.second)}. "
                f"The later binding replaces the earlier one, so the earlier "
                f"definition is silently ignored."
            )
            suggestion = (
                f"Rename one of them, or import with an alias "
                f"({{% from ... import {dup.name} as other_name %}}). "
                f"Set Environment(duplicate_definitions='warn') to downgrade this to a warning."
            )
            if mode == "error":
                err = TemplateSyntaxError(
                    f"{message} {suggestion}",
                    lineno=dup.second.lineno,
                    name=name,
                    filename=filename,
                    source=source,
                )
                err.code = ErrorCode.COMPONENT_DUPLICATE_DEFINITION
                raise err
            results.append(
                TemplateWarning(
                    code=ErrorCode.COMPONENT_DUPLICATE_DEFINITION,
                    message=message,
                    template_name=name,
                    lineno=dup.second.lineno,
                    suggestion=suggestion,
                )
            )
        return results

    def _inherited_block_names(self, start: str, child: str | None) -> set[str] | None:
        """Every block name defined by the parent chain starting at start.

        Returns None when the chain cannot be known: a parent uses a dynamic
        extends, or its AST was not preserved. Cycles stop at the first repeat.
        """
        from kida.nodes import Block, Const, Extends

        names: set[str] = set()
        seen = {child} if child else set()
        current: str | None = start
        while current is not None and current not in seen:
            seen.add(current)
            ast = self.get_template(current).optimized_ast
            if ast is None:
                return None
            body = getattr(ast, "body", ())
            names.update(n.name for n in _iter_nodes(ast) if isinstance(n, Block))
            extends = next((n for n in body if isinstance(n, Extends)), None)
            if extends is None:
                current = None
            elif isinstance(extends.template, Const) and isinstance(extends.template.value, str):
                current = extends.template.value
            else:
                return None
        return names

    def _collect_validation_warnings(
        self,
        ast: TemplateNode,
        name: str | None,
        filename: str | None,
        source: str | None,
    ) -> list[Any]:
        """Collect compile-time validation warnings for one template AST."""
        from kida.environment.import_lint import collect_import_lint_warnings

        return (
            self._check_duplicate_definitions(ast, name, filename, source)
            + self._check_orphan_blocks(ast, name)
            + collect_import_lint_warnings(ast, name=name, source=source)
            + self._collect_component_call_warnings(ast, name)
        )

    def _finalize_template_warnings(
        self,
        template_warnings: list[Any],
        *,
        name: str | None,
        filename: str | None,
        source: str | None,
    ) -> None:
        """Emit warnings, or raise when ``strict_warnings`` promotes K-WARN-*."""
        if self.strict_warnings:
            from kida.exceptions import TemplateSyntaxError

            for warning in template_warnings:
                code = getattr(warning, "code", None)
                value = getattr(code, "value", "")
                if isinstance(value, str) and value.startswith("K-WARN-"):
                    err = TemplateSyntaxError(
                        warning.format_message(),
                        lineno=warning.lineno,
                        name=name,
                        filename=filename,
                        source=source,
                    )
                    err.code = warning.code
                    raise err
        _emit_template_warnings(template_warnings)

    def _check_orphan_blocks(self, ast: TemplateNode, name: str | None) -> list[Any]:
        """Warn about {% block %} overrides that the parent template does not have.

        A child that overrides a block its parent never defines renders nothing
        for that block, with no error. This is the usual cause of an empty page
        body after a typo or a rename in a layout. Only a literal
        {% extends "x" %} is checked, and only when the parent loads.
        """
        from kida.exceptions import ErrorCode, TemplateWarning
        from kida.nodes import Block, Const, Extends

        body = getattr(ast, "body", ())
        extends = next((n for n in body if isinstance(n, Extends)), None)
        if extends is None or not isinstance(extends.template, Const):
            return []
        if not isinstance(extends.template.value, str):
            return []
        own = [n for n in body if isinstance(n, Block)]
        if not own:
            return []
        parent_name = extends.template.value
        if parent_name == name or parent_name in self._collecting_imports:
            return []
        if name is not None:
            self._collecting_imports.add(name)
        try:
            try:
                parent = self.get_template(parent_name)
                parent_blocks = self._inherited_block_names(parent_name, name)
            except TemplateError, TemplateNotFoundError:
                return []
        finally:
            if name is not None:
                self._collecting_imports.discard(name)
        if parent_blocks is None:
            return []
        where = f"'{parent_name}'"
        if parent.filename:
            where += f" ({parent.filename})"
        available = ", ".join(sorted(parent_blocks)) or "none"
        return [
            TemplateWarning(
                code=ErrorCode.BLOCK_NOT_IN_PARENT,
                message=(
                    f"Block '{block.name}' overrides nothing: parent {where} has no block with "
                    f"that name, so its content is never rendered. Parent blocks: {available}."
                ),
                template_name=name,
                lineno=block.lineno,
                suggestion="Rename the block to match the parent, or add it to the parent template.",
            )
            for block in own
            if block.name not in parent_blocks
        ]

    def _collect_component_call_warnings(
        self,
        ast: TemplateNode,
        name: str | None,
    ) -> list[Any]:
        """Recompute import-sensitive call diagnostics from the current loader state."""
        if not self.validate_calls:
            return []
        from kida.analysis.analyzer import BlockAnalyzer

        analyzer = BlockAnalyzer()
        imported_defs = self._collect_imported_def_metadata(ast, name)
        call_issues = analyzer.validate_calls_with_external_defs(ast, imported_defs)
        return [_component_call_warning(issue, name or "<string>") for issue in call_issues]

    def install_translations(self, translations: Any) -> None:
        """Install a gettext translations object.

        The object must have gettext() and ngettext() methods
        (standard library gettext.GNUTranslations interface).
        """
        self.install_gettext_callables(
            gettext=translations.gettext,
            ngettext=translations.ngettext,
        )

    def install_gettext_callables(
        self,
        gettext: Any,
        ngettext: Any,
    ) -> None:
        """Install gettext/ngettext functions directly.

        These are registered as template globals `_` and `_n`, and
        stored as `_gettext`/`_ngettext` for compiler namespace access.
        """
        self.globals["_"] = gettext
        self.globals["_n"] = ngettext
        self._gettext = gettext
        self._ngettext = ngettext

    def _resolve_bytecode_cache(self) -> BytecodeCache | None:
        """Resolve bytecode cache from configuration.

        Auto-detection logic:
            - If bytecode_cache is False: disabled
            - If bytecode_cache is BytecodeCache: use it
            - If bytecode_cache is None and loader is FileSystemLoader:
              auto-create cache in first search path's __pycache__/kida/,
              or in a per-user cache directory when Kida is frozen or that
              location is not writable (see kida.environment.frozen)

        Returns:
            Resolved BytecodeCache or None if disabled/unavailable.
        """

        from kida.bytecode_cache import BytecodeCache

        # Explicit disable
        if self.bytecode_cache is False:
            return None

        # User-provided cache
        if isinstance(self.bytecode_cache, BytecodeCache):
            return self.bytecode_cache

        # Auto-detect from FileSystemLoader
        if isinstance(self.loader, FileSystemLoader) and self.loader._paths:
            first_path = self.loader._paths[0]
            # Only auto-create cache when the path is absolute — a relative
            # or malformed path (e.g. from str(list_of_paths)) would pollute
            # the working directory with garbage.
            if not first_path.is_absolute():
                return None
            # Use __pycache__/kida/ in first search path (follows Python
            # convention) unless frozen or read-only; then a per-user cache.
            from kida.environment.frozen import auto_bytecode_cache_dir

            cache_dir = auto_bytecode_cache_dir(first_path)
            if cache_dir is None:
                return None
            return BytecodeCache(cache_dir)

        # No auto-detection possible (DictLoader, no loader, etc.)
        return None

    @property
    def filters(self) -> FilterRegistry:
        """Get filters as dict-like registry."""
        return FilterRegistry(self, "_filters")

    @property
    def tests(self) -> FilterRegistry:
        """Get tests as dict-like registry."""
        return FilterRegistry(self, "_tests")

    def add_filter(self, name: str, func: Callable[..., Any]) -> None:
        """Add a filter (copy-on-write).

        Args:
            name: Filter name (used in templates as {{ x | name }})
            func: Filter function

        If *func* was decorated with :func:`kida.pure`, the filter is
        automatically registered as pure, enabling compile-time evaluation
        when all inputs are statically known.

        Raises:
            TypeError: If ``func`` is not callable or cannot accept the piped
                value as its first positional argument. Callables whose
                signature cannot be inspected are accepted.
        """
        validate_filter(name, func)
        new_filters = self._filters.copy()
        new_filters[name] = func
        self._filters = new_filters

        # Auto-detect @pure decorator and register for partial evaluation
        if getattr(func, "_kida_pure", False):
            self.pure_filters = self.pure_filters | {name}

    def add_test(self, name: str, func: Callable[..., Any]) -> None:
        """Add a test (copy-on-write).

        Args:
            name: Test name (used in templates as {% if x is name %})
            func: Test function returning bool

        Raises:
            TypeError: If ``func`` is not callable or cannot accept the tested
                value as its first positional argument. Callables whose
                signature cannot be inspected are accepted.
        """
        validate_test(name, func)
        new_tests = self._tests.copy()
        new_tests[name] = func
        self._tests = new_tests

    def add_global(self, name: str, value: Any) -> None:
        """Add a global variable (copy-on-write).

        Args:
            name: Global name (used in templates as {{ name }})
            value: Any value (variable, function, etc.)
        """
        new_globals = self.globals.copy()
        new_globals[name] = value
        self.globals = new_globals
        self._filtered_globals = None  # invalidate cache
        self._filtered_globals_source: dict[str, Any] | None = None

    def get_filtered_globals(self) -> dict[str, Any]:
        """Return globals dict with UNDEFINED values removed (cached).

        The result is cached, but the cache is automatically refreshed if
        the public ``globals`` mapping has been mutated or replaced since the
        last computation.
        """
        if self._filtered_globals is None or self._filtered_globals_source != self.globals:
            from kida.template.helpers import UNDEFINED

            self._filtered_globals = {k: v for k, v in self.globals.items() if v is not UNDEFINED}
            self._filtered_globals_source = self.globals.copy()
        return self._filtered_globals

    def update_filters(self, filters: dict[str, Callable[..., Any]]) -> None:
        """Add multiple filters at once (copy-on-write).

        Args:
            filters: Dict mapping filter names to functions

        Example:
            >>> env.update_filters({"double": lambda x: x * 2, "triple": lambda x: x * 3})

        Raises:
            TypeError: If any filter is not callable or cannot accept the piped
                value. No filter from this batch is published when one is rejected.
        """
        for filter_name, func in filters.items():
            validate_filter(filter_name, func)
        new_filters = self._filters.copy()
        new_filters.update(filters)
        self._filters = new_filters

    def update_tests(self, tests: dict[str, Callable[..., Any]]) -> None:
        """Add multiple tests at once (copy-on-write).

        Args:
            tests: Dict mapping test names to functions

        Example:
            >>> env.update_tests({"positive": lambda x: x > 0, "negative": lambda x: x < 0})

        Raises:
            TypeError: If any test is not callable or cannot accept the tested
                value. No test from this batch is published when one is rejected.
        """
        for test_name, func in tests.items():
            validate_test(test_name, func)
        new_tests = self._tests.copy()
        new_tests.update(tests)
        self._tests = new_tests

    def get_template(self, name: str, *, caller: str | None = None) -> Template:
        """Load and cache a template by name.

        Args:
            name: Template identifier (e.g., ``"index.html"``). May start
                with ``./`` or ``../`` for resolution relative to the
                calling template — see ``caller``.
            caller: Logical name of the template issuing the request.
                Required when ``name`` is a relative path. Supplied
                automatically by ``{% include %}``, ``{% extends %}``,
                ``{% embed %}``, and ``{% from ... import ... %}`` at
                render time.

        Returns:
            Compiled Template object

        Raises:
            TemplateNotFoundError: If template doesn't exist, the name is
                relative without a caller, or resolution escapes the
                template root.
            TemplateSyntaxError: If template has syntax errors

        Note:
            With auto_reload=True (default), templates are checked for source changes
            using hash comparison. If source changed, cache is invalidated and template
            is reloaded. This ensures templates reflect filesystem changes.
        """
        return self._get_template(name, caller=caller)

    def _chain_lookup(self) -> Callable[..., Template]:
        """Share successful filesystem probes within a single inheritance walk."""
        lookup = self.get_template
        if (
            not self.auto_reload
            or type(self.loader) not in (FileSystemLoader, ChoiceLoader)
            or getattr(lookup, "__func__", None) is not Environment.get_template
        ):
            return lookup

        from functools import partial

        return partial(self._get_template, probes={})

    def _get_template(
        self, name: str, *, caller: str | None = None, probes: _FileProbes | None = None
    ) -> Template:
        if self.loader is None:
            from kida.exceptions import ErrorCode, TemplateRuntimeError

            raise TemplateRuntimeError(
                "No loader configured",
                code=ErrorCode.NO_LOADER,
                suggestion="Pass a loader to Environment: "
                "Environment(loader=FileSystemLoader('templates/'))",
            )

        if name.startswith("@"):
            name = self._resolve_alias(name)

        name = resolve_template_name(name, caller=caller)

        # Fast path: cache hit when auto_reload=False (avoids _cache_lock overhead)
        if not self.auto_reload:
            cached: Template | None = self._cache.get(name)
            if cached is not None:
                log_cache("memory", "hit", name)
                return cached

        loader = self.loader
        previous = None
        file_info = None
        if self.auto_reload and type(loader) is FileSystemLoader and name in self._cache:
            # Probe only the built-in loader's immutable paths. File resolution
            # and stat can block, so avoid serializing unrelated cache hits.
            previous = self._cache.get(name)
            if previous is not None:
                saved = probes.get(name) if probes is not None else None
                if saved and saved[0] is loader and saved[1] is previous:
                    file_info = saved[2]
                else:
                    try:
                        file_info = loader._resolve_file(name)
                    except OSError:
                        # Retry via the normal stale check and its source fallback.
                        file_info = None

        with self._cache_lock:
            # Check cache (thread-safe LRU)
            cached = self._cache.get(name)
            if cached is not None:
                # With auto_reload=True, verify source hasn't changed
                if self.auto_reload:
                    # A concurrent invalidation or eviction may have replaced
                    # this entry, even with identical name, size and mtime.
                    if previous is not cached or self.loader is not loader:
                        previous = None
                        file_info = None
                    if self._is_template_stale(name, previous, file_info, probes):
                        # Source changed - invalidate cache and reload
                        self._cache.delete(name)
                        self._template_hashes.pop(name, None)
                        self._template_mtimes.pop(name, None)
                        self._template_sizes.pop(name, None)
                        self._template_deps.pop(name, None)
                        self._analysis_cache.pop(name, None)  # Invalidate analysis cache
                    else:
                        # Source unchanged - return cached template
                        template: Template = cached
                        log_cache("memory", "hit", name)
                        return template
                else:
                    # auto_reload=False - return cached without checking
                    template = cached
                    log_cache("memory", "hit", name)
                    return template

            # Load and compile
            log_cache("memory", "miss", name)
            loader = self.loader
            if type(loader) is FileSystemLoader or type(loader) is ChoiceLoader:
                source, filename, load_info = loader._get_source_with_probe(name)
            else:
                source, filename = loader.get_source(name)
                load_info = None

            # A sealed precompiled cache is addressed by name and ABI tag.
            # Hashing the source would defeat that load and is skipped.
            use_precompiled = self._uses_precompiled_manifest()
            source_hash: str | None
            if use_precompiled:
                source_hash = None
            else:
                from kida.bytecode_cache import hash_source

                source_hash = hash_source(source)

            template = self._compile(
                source,
                name,
                filename,
                static_context=self.static_context,
                use_precompiled_manifest=use_precompiled,
            )

            # Update cache (LRU handles eviction)
            self._cache.set(name, template)
            if source_hash is not None:
                self._template_hashes[name] = source_hash
                # A post-compile stat can describe a newer edit than the source
                # just compiled. Use the built-in loader's pre-read observation.
                if load_info is not None:
                    self._template_mtimes[name] = load_info[1]
                    self._template_sizes[name] = load_info[2]
                elif filename is not None:
                    try:
                        st = Path(filename).stat()
                        self._template_mtimes[name] = file_stamp(st)
                        self._template_sizes[name] = st.st_size
                    except OSError:
                        self._template_mtimes.pop(name, None)
                        self._template_sizes.pop(name, None)
            self._record_template_deps(name, template)

            return template

    def _resolve_alias(self, name: str) -> str:
        """Substitute ``@alias/path`` with the configured alias root.

        Raises TemplateNotFoundError when the alias is unknown or when no
        aliases are configured on this Environment.
        """
        rest = name[1:]  # strip leading '@'
        if "/" in rest:
            alias_key, alias_path = rest.split("/", 1)
        else:
            alias_key, alias_path = rest, ""

        aliases = self.template_aliases or {}
        if alias_key not in aliases:
            configured = sorted(f"@{k}/" for k in aliases)
            hint = (
                f"Configured aliases: {', '.join(configured)}"
                if configured
                else "No template aliases are configured on this Environment."
            )
            raise TemplateNotFoundError(f"Unknown template alias '@{alias_key}/'. {hint}")

        root = aliases[alias_key].strip("/")
        return f"{root}/{alias_path}" if alias_path else root

    def _uses_precompiled_manifest(self) -> bool:
        """True when loads should trust a readonly manifest and skip hashing."""
        cache = self._bytecode_cache
        if cache is None or not cache.readonly or self.auto_reload:
            return False
        return cache.has_manifest

    def precompile(
        self,
        names: Iterable[str] | None = None,
        *,
        cache: BytecodeCache | Path,
    ) -> PrecompileReport:
        """Compile reachable templates into ``cache`` and return a report.

        ``names`` selects the roots. When it is omitted, every template the
        loader lists is a root. Static ``include``, ``extends``, ``import``,
        and ``embed`` targets are compiled too, including names written as
        ``./file.html``. A syntax, decode, or missing-template error becomes
        a row in the report. Other templates are still written. The cache
        manifest lists only the successes, sorted, with no timestamps.

        Args:
            names: Template names to start from. ``None`` starts from
                ``loader.list_templates()``.
            cache: Writable :class:`~kida.bytecode_cache.BytecodeCache`, or a
                directory path. A path creates a writable cache there.

        Returns:
            Report whose JSON form is also what ``kida compile`` prints.

        Raises:
            TemplateRuntimeError: If no loader is configured.
            ValueError: If ``cache`` is readonly.
            TypeError: If ``cache`` is not a cache or a path.
        """
        from kida.bytecode_cache import (
            PRECOMPILE_SCHEMA,
            BytecodeCache,
            PrecompileEntry,
            PrecompileReport,
            hash_source,
        )

        if self.loader is None:
            from kida.exceptions import ErrorCode, TemplateRuntimeError

            raise TemplateRuntimeError(
                "No loader configured",
                code=ErrorCode.NO_LOADER,
                suggestion="Pass a loader to Environment before precompile().",
            )
        if isinstance(cache, (str, Path)):
            cache = BytecodeCache(Path(cache))
        elif not isinstance(cache, BytecodeCache):
            raise TypeError("cache must be a BytecodeCache or a path")
        if cache.readonly:
            raise ValueError(
                "precompile requires a writable cache; "
                "construct BytecodeCache without readonly=True"
            )

        roots = list(self.loader.list_templates()) if names is None else list(names)
        queue: list[str] = []
        seen: set[str] = set()
        entries: list[PrecompileEntry] = []
        for root_name in roots:
            try:
                canonical = _canonicalize_template_name(root_name)
            except TemplateNotFoundError as exc:
                if root_name not in seen:
                    seen.add(root_name)
                    entries.append(PrecompileEntry(name=root_name, error=str(exc)))
                continue
            if canonical not in seen:
                queue.append(canonical)

        while queue:
            name = queue.pop(0)
            if name in seen:
                continue
            seen.add(name)
            try:
                source, filename = self.loader.get_source(name)
                template = self._compile(
                    source,
                    name,
                    filename,
                    static_context=self.static_context,
                    bytecode_cache=cache,
                )
            except (TemplateError, OSError, UnicodeError) as exc:
                entries.append(PrecompileEntry(name=name, error=str(exc)))
                continue
            source_hash = hash_source(source)
            entries.append(PrecompileEntry(name=name, source_hash=source_hash))
            ast = template.optimized_ast
            if ast is None:
                ast = self._prepare_template_ast(
                    source,
                    name,
                    filename,
                    static_context=self.static_context,
                    should_escape=self.select_autoescape(name),
                )
            queue.extend(
                dependency
                for dependency in _static_template_dependencies(ast, name)
                if dependency not in seen
            )

        entries.sort(key=lambda entry: entry.name)
        cache.write_manifest(
            [
                (entry.name, entry.source_hash)
                for entry in entries
                if entry.error is None and entry.source_hash is not None
            ]
        )
        return PrecompileReport(abi=cache.abi, templates=tuple(entries), schema=PRECOMPILE_SCHEMA)

    def from_string(
        self,
        source: str,
        name: str | None = None,
        *,
        static_context: dict[str, Any] | None = None,
    ) -> Template:
        """Compile a template from a string.

        Args:
            source: Template source code
            name: Template name for error messages and bytecode caching.
                When a ``bytecode_cache`` is configured, providing a name
                enables persistent caching of the compiled template.
                Without a name, the template is compiled fresh each time.
            static_context: Values known at compile time.  Expressions
                that depend only on these values are evaluated during
                compilation and replaced with constants in the bytecode.
                This enables near-``str.format()`` speed for static regions.

        Returns:
            Compiled Template object

        Note:
            String templates are NOT cached in the in-memory LRU cache.
            Use ``get_template()`` with a loader for in-memory caching.

        Example:
            >>> site = {"title": "My Blog", "nav": [...]}
            >>> tmpl = env.from_string(
            ...     "<title>{{ site.title }}</title>",
            ...     static_context={"site": site},
            ... )
            >>> tmpl.render()  # site.title is pre-baked as "My Blog"
            '<title>My Blog</title>'
        """
        # Use provided static_context, or fall back to environment-level
        resolved_static = static_context if static_context is not None else self.static_context
        return self._compile(source, name, None, static_context=resolved_static)

    def _prepare_template_ast(
        self,
        source: str,
        name: str | None,
        filename: str | None,
        *,
        static_context: dict[str, Any] | None,
        should_escape: bool,
    ) -> TemplateNode:
        """Parse and optimize source identically for cold and cache fallback paths."""
        from kida.parser import Parser

        lexer = Lexer(source, self._lexer_config)
        try:
            tokens = list(lexer.tokenize())
        except LexerError as exc:
            # Lexer errors carry no template identity; attach it for diagnostics.
            exc.filename = filename or name  # ty: ignore[unresolved-attribute]
            exc.args = (exc._format_message(),)
            raise
        parser = Parser(
            tokens,
            name,
            filename,
            source,
            autoescape=should_escape,
            extension_tags=self._extension_tags or None,
        )
        ast = parser.parse()

        from kida.compiler.partial_eval import eliminate_dead_code

        with fold_limits(self.max_int_bits, self.max_sequence_size):
            ast = eliminate_dead_code(ast)
        if not static_context:
            return ast

        from kida.compiler.partial_eval import partial_evaluate

        escape_fn = None
        if should_escape:
            from kida.utils.html import Markup

            escape_fn = Markup.escape

        from kida.utils.constants import PURE_FILTERS_ALL

        with fold_limits(self.max_int_bits, self.max_sequence_size):
            return partial_evaluate(
                ast,
                static_context,
                escape_func=escape_fn,
                pure_filters=PURE_FILTERS_ALL | frozenset(self.pure_filters),
                filter_callables=self._filters,
                inline_components=self.inline_components,
            )

    def _template_from_cached_artifact(
        self,
        artifact: Any,
        source: str,
        name: str | None,
        filename: str | None,
        *,
        static_context: dict[str, Any] | None,
        should_escape: bool,
    ) -> Template:
        """Build a template from a cache hit without calling the compiler."""
        analysis_ast = artifact.ast if artifact.ast is not None else None
        if (self.preserve_ast or self.validate_calls) and analysis_ast is None:
            analysis_ast = self._prepare_template_ast(
                source,
                name,
                filename,
                static_context=static_context,
                should_escape=should_escape,
            )
        validation_warnings = (
            self._collect_validation_warnings(analysis_ast, name, filename, source)
            if analysis_ast is not None
            else []
        )
        template = Template(
            self,
            artifact.code,
            name,
            filename,
            optimized_ast=analysis_ast if self.preserve_ast else None,
            source=source,
            precomputed=artifact.precomputed,
        )
        stored_warnings = list(artifact.compiler_warnings or ())
        all_warnings = validation_warnings + stored_warnings
        template._compile_warnings = all_warnings
        self._finalize_template_warnings(all_warnings, name=name, filename=filename, source=source)
        return template

    def _compile_ast(
        self, ast: TemplateNode, name: str | None, filename: str | None
    ) -> tuple[Any, Any, list[Any]]:
        """Compile a prepared AST and return code, precomputed data, and warnings."""
        from kida.compiler import Compiler

        compiler = Compiler(self)
        code = compiler.compile(ast, name, filename)
        precomputed = compiler.precomputed or None
        # Deduplicate warnings (body is compiled multiple times for sync/stream/async)
        seen: set[tuple[Any, ...]] = set()
        compile_warnings: list[Any] = []
        for w in compiler.warnings:
            key = (w.code, w.message, w.lineno)
            if key not in seen:
                seen.add(key)
                compile_warnings.append(w)
        return code, precomputed, compile_warnings

    def _compile(
        self,
        source: str,
        name: str | None,
        filename: str | None,
        *,
        static_context: dict[str, Any] | None = None,
        bytecode_cache: BytecodeCache | None = None,
        use_precompiled_manifest: bool = False,
    ) -> Template:
        """Compile template source to Template object.

        Uses bytecode cache when configured for fast cold-start.
        Preserves AST for introspection when self.preserve_ast=True (default).

        When ``static_context`` is provided, runs a partial evaluation pass
        before compilation to replace static expressions with constants.

        ``bytecode_cache`` overrides the environment cache for this compile.
        ``use_precompiled_manifest`` loads a readonly manifest by name and ABI
        and does not hash ``source``.
        """
        cache = self._bytecode_cache if bytecode_cache is None else bytecode_cache
        # Check bytecode cache first (for fast cold-start). Static context and
        # warning-affecting compiler configuration participate in the key.
        source_hash = None
        context_hash = _hash_compile_context(
            static_context,
            jinja2_compat_warnings=self.jinja2_compat_warnings,
        )
        should_escape = self.select_autoescape(name)
        if cache is not None and name is None:
            from kida.bytecode_cache import hash_source

            warn_key = hash_source(source)
            if warn_key not in self._from_string_warned:
                import warnings

                self._from_string_warned.add(warn_key)
                warnings.warn(
                    "from_string() without name= bypasses bytecode cache. "
                    "Pass name='my_template' to enable caching.",
                    stacklevel=3,
                )
        if use_precompiled_manifest and cache is not None and name is not None:
            from kida.bytecode_cache import PrecompiledCacheError

            try:
                precompiled = cache.load_precompiled(name, context_hash=context_hash)
            except PrecompiledCacheError:
                if cache.on_mismatch != "recompile":
                    raise
            else:
                log_cache("bytecode", "hit", name)
                return self._template_from_cached_artifact(
                    precompiled,
                    source,
                    name,
                    filename,
                    static_context=static_context,
                    should_escape=should_escape,
                )
        if cache is not None and name is not None:
            from kida.bytecode_cache import hash_source

            source_hash = hash_source(source)
            cached_artifact = cache._get_artifact(name, source_hash, context_hash=context_hash)
            if cached_artifact is not None and cached_artifact.compiler_warnings is not None:
                log_cache("bytecode", "hit", name)
                return self._template_from_cached_artifact(
                    cached_artifact,
                    source,
                    name,
                    filename,
                    static_context=static_context,
                    should_escape=should_escape,
                )
            elif cache is not None and name is not None:
                log_cache("bytecode", "miss", name)

        compile_started = time.perf_counter() if compile_logging_enabled() else 0.0
        try:
            ast = self._prepare_template_ast(
                source,
                name,
                filename,
                static_context=static_context,
                should_escape=should_escape,
            )
            code, precomputed, compile_warnings = self._compile_ast(ast, name, filename)
        except TemplateSyntaxError as exc:
            # Compiler errors know their line but not the source text; keep it
            # so diagnostics can show an excerpt.
            if exc.source is None:
                exc.source = source
                exc.args = (exc._format_message(),)
            raise

        validation_warnings = self._collect_validation_warnings(ast, name, filename, source)

        # Preserve AST for introspection if enabled
        optimized_ast = ast if self.preserve_ast else None

        # Cache compiler warnings with bytecode. Call-validation warnings are
        # intentionally recomputed because imported signatures can change
        # independently of this template's source hash.
        if cache is not None and name is not None and source_hash is not None:
            cache._set_artifact(
                name,
                source_hash,
                code,
                context_hash=context_hash,
                ast=ast if self.preserve_ast or self.validate_calls else None,
                precomputed=precomputed,
                compiler_warnings=tuple(compile_warnings),
            )

        tmpl = Template(
            self,
            code,
            name,
            filename,
            optimized_ast=optimized_ast,
            source=source,
            precomputed=precomputed,
        )
        tmpl._compile_warnings = validation_warnings + compile_warnings

        all_warnings = validation_warnings + compile_warnings
        self._finalize_template_warnings(all_warnings, name=name, filename=filename, source=source)

        if compile_started:
            log_compile(name, compile_started)
        return tmpl

    def _is_template_stale(
        self,
        name: str,
        cached_template: Template | None = None,
        file_info: FileProbe | None = None,
        probes: _FileProbes | None = None,
    ) -> bool:
        """Check if a cached template is stale.

        A template is stale when any of these changed since it was compiled:

        1. its source (file stamp and size first, then a source hash),
        2. which file the loader resolves the name to (a higher-priority search
           path gained or lost a file with the same name), or
        3. when validate_calls is on, a template it imports components from
           (its call-site warnings were computed against the old signatures).

        Args:
            name: Template identifier
            cached_template: Cache entry revalidated under the environment lock.
            file_info: Filename, file stamp and size from its filesystem probe.
            probes: File observations local to this inheritance walk.

        Returns:
            True if the cached template must be recompiled, False if unchanged
        """
        if name not in self._template_hashes:
            return True

        try:
            if self.loader is None:
                return True

            if cached_template is None:
                cached_template = self._cache.get(name)
            cached_filename = cached_template.filename if cached_template is not None else None
            loader = self.loader
            resolver = getattr(loader, "resolve_filename", None)
            if type(loader) is ChoiceLoader:
                saved = probes.get(name) if probes is not None else None
                if saved and saved[0] is loader and saved[1] is cached_template:
                    file_info = saved[2]
                    resolved_filename = file_info[0]
                else:
                    resolved_filename, file_info = loader._resolve_for_reload(name)
            elif file_info is not None:
                resolved_filename = file_info[0]
            else:
                resolved_filename = resolver(name) if resolver is not None else None

            # None from a resolver can mean a higher-priority in-memory
            # source won. The old file's mtime says nothing about that source.
            resolution_changed = resolver is not None and resolved_filename != cached_filename

            source_unchanged = False
            cached_mtime = self._template_mtimes.get(name)
            if file_info is not None:
                _, mtime, size = file_info
                source_unchanged = (
                    not resolution_changed
                    and cached_mtime == mtime
                    and self._template_sizes.get(name) == size
                )
            elif (
                cached_mtime is not None and not resolution_changed and cached_filename is not None
            ):
                try:
                    st = Path(cached_filename).stat()
                    cached_size = self._template_sizes.get(name)
                    if file_stamp(st) == cached_mtime and (
                        cached_size is None or st.st_size == cached_size
                    ):
                        source_unchanged = True
                except OSError as exc:
                    # A stat failure does not prove staleness. Preserve
                    # correctness by falling through to the source hash.
                    logger.debug(
                        "Template mtime unavailable for %s; falling back to source hash: %s",
                        cached_filename,
                        exc,
                    )

            if not source_unchanged:
                # Slow path: read source and compare hash and resolved file
                source, filename = self.loader.get_source(name)
                from kida.bytecode_cache import hash_source

                if filename != cached_filename and (
                    resolver is not None or (filename is not None and cached_filename is not None)
                ):
                    return True
                if hash_source(source) != self._template_hashes[name]:
                    return True

                if (
                    file_info is not None
                    and filename is not None
                    and filename == cached_filename
                    and not resolution_changed
                ):
                    # An identical save only needs one hash check. Require the
                    # same file on both sides of the read before recording it.
                    st = Path(filename).stat()
                    if (filename, file_stamp(st), st.st_size) != file_info:
                        return True
                    self._template_mtimes[name] = file_info[1]
                    self._template_sizes[name] = file_info[2]

            if probes is not None:
                if file_info is not None and cached_template is not None:
                    probes[name] = (loader, cached_template, file_info)
                return self._dependencies_changed(name, probes)
            return self._dependencies_changed(name)
        except TemplateNotFoundError, OSError, UnicodeDecodeError:
            return True

    def _record_template_deps(self, name: str, template: Template) -> None:
        """Remember which templates this one imports components from (validate_calls only).

        Call-site warnings are computed against the imported templates'
        signatures at compile time, so the cached template is only valid while
        those imports are still the same objects.
        """
        self._template_deps.pop(name, None)
        ast = template.optimized_ast
        if ast is None:
            return
        deps: dict[str, Any] = {}
        for dep_name in _static_template_dependencies(
            ast, name, extends_only=not self.validate_calls
        ):
            dep = self._cache.get(dep_name)
            if dep is not None:
                deps[dep_name] = dep
        if deps:
            self._template_deps[name] = deps

    def _dependencies_changed(self, name: str, probes: _FileProbes | None = None) -> bool:
        deps = self._template_deps.get(name)
        if not deps:
            return False
        if name in self._stale_check_stack:  # circular imports: do not recurse forever
            return False
        self._stale_check_stack.add(name)
        try:
            for dep_name, recorded in deps.items():
                try:
                    if probes is None:
                        current = self.get_template(dep_name)
                    else:
                        current = self._get_template(dep_name, probes=probes)
                except TemplateError:
                    return True
                if current is not recorded:
                    return True
            return False
        finally:
            self._stale_check_stack.discard(name)

    def clear_template_cache(self, names: list[str] | None = None) -> None:
        """Clear template cache (optional, for external invalidation).

        Useful when an external system (e.g., Bengal) detects template changes
        and wants to force cache invalidation without waiting for hash check.

        Args:
            names: Specific template names to clear, or None to clear all

        Example:
            >>> env.clear_template_cache()  # Clear all
            >>> env.clear_template_cache(["base.html", "page.html"])  # Clear specific
        """
        with self._cache_lock:
            if names is None:
                # Clear all templates
                self._cache.clear()
                self._template_hashes.clear()
                self._template_mtimes.clear()
                self._template_sizes.clear()
                self._template_deps.clear()
                self._analysis_cache.clear()
                self._structure_manifest_cache.clear()
            else:
                # Clear specific templates
                for name in names:
                    self._cache.delete(name)
                    self._template_hashes.pop(name, None)
                    self._template_mtimes.pop(name, None)
                    self._template_sizes.pop(name, None)
                    self._template_deps.pop(name, None)
                    self._analysis_cache.pop(name, None)  # Invalidate analysis cache
                    self._structure_manifest_cache.pop(name, None)

    def get_template_structure(self, name: str) -> TemplateStructureManifest | None:
        """Return lightweight manifest with extends, blocks, and dependencies.

        Unlike ``template_metadata()``, this follows ``{% extends %}`` and
        includes parent blocks. The parent is loaded for that report.
        """
        with self._cache_lock:
            # Only validated, normalized keys enter the cache.
            cached = self._structure_manifest_cache.get(name)
            if cached is None:
                try:
                    name = normalize_template_name(name)
                except TemplateNotFoundError:
                    return None
                cached = self._structure_manifest_cache.get(name)
            if cached and cached.hashes != cached.manifest.block_hashes:
                cached = None
            if cached and cached.direct_lookup and not self.auto_reload and self.loader is not None:
                # Only a complete, alias-free chain can skip resolution.
                # Parents can be evicted or invalidated independently.
                for revision in cached.revisions:
                    current = revision()
                    if (
                        current is None
                        or (key := current.name) is None
                        or self._cache.get(key) is not current
                    ):
                        break
                else:
                    return cached.manifest

            try:
                lookup = self._chain_lookup()
                template = lookup(name)
                local = template.template_metadata()
                if local is None:
                    return None
                chain = metadata_chain(template, local, lookup)
            except TemplateNotFoundError, TemplateSyntaxError:
                return None

            # Reload and alias resolution still go through the loader. Reuse
            # the aggregate only after checking the entire resolved chain.
            revisions = tuple(weakref.ref(t) for t, _ in chain)
            if cached and cached.revisions == revisions:
                return cached.manifest

            from kida.analysis.metadata import TemplateStructureManifest

            meta = overlay_metadata(chain)
            manifest = TemplateStructureManifest(
                name=meta.name,
                extends=meta.extends,
                block_names=tuple(meta.blocks.keys()),
                block_hashes={
                    block_name: block_meta.block_hash
                    for block_name, block_meta in meta.blocks.items()
                },
                dependencies=meta.all_dependencies(),
            )
            if cached and cached.manifest == manifest:
                manifest = cached.manifest
            direct_lookup = (
                not chain[-1][1].extends
                and not name.startswith("@")
                and not any(m.extends and m.extends.startswith("@") for _, m in chain)
                and type(self).get_template is Environment.get_template
            )
            self._structure_manifest_cache[name] = _StructureEntry(
                manifest, revisions, MappingProxyType(manifest.block_hashes.copy()), direct_lookup
            )
            return manifest

    def render(self, template_name: str, *args: Any, **kwargs: Any) -> str:
        """Render a template by name with context.

        Convenience method combining get_template() and render().

        Args:
            template_name: Template identifier (e.g., "index.html")
            *args: Single dict of context variables (optional)
            **kwargs: Context variables as keyword arguments

        Returns:
            Rendered template as string

        Example:
            >>> env.render("email.html", user=user, items=items)
            '...'
        """
        return self.get_template(template_name).render(*args, **kwargs)

    def render_string(self, source: str, *args: Any, **kwargs: Any) -> str:
        """Compile and render a template string.

        Convenience method combining from_string() and render().

        Args:
            source: Template source code
            *args: Single dict of context variables (optional)
            **kwargs: Context variables as keyword arguments

        Returns:
            Rendered template as string

        Example:
            >>> env.render_string("Hello, {{ name }}!", name="World")
            'Hello, World!'
        """
        return self.from_string(source).render(*args, **kwargs)

    def filter(self, name: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator to register a filter function.

        Args:
            name: Filter name (defaults to function name)

        Returns:
            Decorator function

        Example:
            >>> @env.filter()
            ... def double(value):
            ...     return value * 2

            >>> @env.filter("twice")
            ... def my_double(value):
            ...     return value * 2
        """

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            filter_name = name if name is not None else getattr(func, "__name__", "<anonymous>")
            self.add_filter(filter_name, func)
            return func

        return decorator

    def test(self, name: str | None = None) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        """Decorator to register a test function.

        Args:
            name: Test name (defaults to function name)

        Returns:
            Decorator function

        Example:
            >>> @env.test()
            ... def is_prime(value):
            ...     return value > 1 and all(value % i for i in range(2, value))
        """

        def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
            test_name = name if name is not None else getattr(func, "__name__", "<anonymous>")
            self.add_test(test_name, func)
            return func

        return decorator

    def select_autoescape(self, name: str | None) -> bool:
        """Determine if autoescape should be enabled for a template.

        For ``.kida`` files the inner extension drives the decision: e.g.
        ``page.html.kida`` → ``.html`` → escape, ``README.md.kida`` → ``.md``
        → no escape.  A bare ``.kida`` file (no inner extension) is treated as
        plain text (no escaping).

        Args:
            name: Template name (may be None for string templates)

        Returns:
            True if autoescape should be enabled
        """
        if isinstance(self.autoescape, str):
            mode = self.autoescape.strip().lower()
            if mode == "false":
                return False
            if mode in {"true", "terminal", "markdown"}:
                return True
            msg = f"Unknown autoescape mode: {self.autoescape!r}"
            raise ValueError(msg)
        if callable(self.autoescape):
            return self.autoescape(name)
        # For bool autoescape=True, honour .kida double-extension convention
        if self.autoescape and name is not None and name.endswith(".kida"):
            inner = name.removesuffix(".kida")
            if "." in inner.split("/")[-1]:
                # Has an inner extension — check if it's an HTML-like extension
                ext = inner.rsplit(".", 1)[-1].lower()
                return ext in {"html", "htm", "xhtml", "xml", "svg"}
            # Bare .kida — treat as plain text (no escaping)
            return False
        return self.autoescape

    def clear_cache(self, include_bytecode: bool = False) -> None:
        """Clear all cached templates and fragments.

        Call this to release memory when templates are no longer needed,
        or when template files have been modified and need reloading.

        Args:
            include_bytecode: Also clear persistent bytecode cache (default: False)

        Example:
            >>> env.clear_cache()  # Clear memory caches only
            >>> env.clear_cache(include_bytecode=True)  # Clear everything
        """
        self.clear_template_cache()
        self._fragment_cache.clear()
        if include_bytecode and self._bytecode_cache is not None:
            self._bytecode_cache.clear()

    def clear_fragment_cache(self) -> None:
        """Clear only the fragment cache (keep template cache)."""
        self._fragment_cache.clear()

    def clear_bytecode_cache(self) -> int:
        """Clear persistent bytecode cache.

        Returns:
            Number of cache files removed.
        """
        if self._bytecode_cache is not None:
            return self._bytecode_cache.clear()
        return 0

    def cache_info(self) -> dict[str, Any]:
        """Return cache statistics.

        Returns cache statistics for template and fragment caches.

        Returns:
            Dict with cache statistics including hit/miss rates.

        Example:
            >>> info = env.cache_info()
            >>> print(f"Templates: {info['template']['size']}/{info['template']['max_size']}")
            >>> print(f"Template hit rate: {info['template']['hit_rate']:.1%}")
            >>> if info['bytecode']:
            ...     print(f"Bytecode files: {info['bytecode']['file_count']}")
        """
        info: dict[str, Any] = {
            "template": self._cache.stats(),
            "fragment": self._fragment_cache.stats(),
        }
        if self._bytecode_cache is not None:
            info["bytecode"] = self._bytecode_cache.stats()
        else:
            info["bytecode"] = None
        return info


def _hash_static_context(static_context: dict[str, Any] | None) -> str | None:
    """Hash static context deterministically for bytecode cache keys."""
    if static_context is None:
        return None
    try:
        canonical = json.dumps(
            static_context,
            sort_keys=True,
            separators=(",", ":"),
            default=repr,
        )
    except TypeError, ValueError:
        canonical = repr(static_context)
    return sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _hash_compile_context(
    static_context: dict[str, Any] | None,
    *,
    jinja2_compat_warnings: bool,
) -> str | None:
    """Hash code- and compiler-warning-affecting cache configuration."""
    static_hash = _hash_static_context(static_context)
    # Preserve the established artifact path for the default configuration so
    # direct cache consumers can continue to locate Environment-written code.
    if jinja2_compat_warnings:
        return static_hash
    payload = {
        "jinja2_compat_warnings": False,
        "static_context": static_hash,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()[:16]
