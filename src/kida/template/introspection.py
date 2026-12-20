"""Template introspection mixin (RFC: kida-template-introspection).

Adds static analysis and metadata methods to the Template class
via mixin inheritance.

"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, cast
from weakref import ref

if TYPE_CHECKING:
    import weakref
    from collections.abc import Callable

    from kida.analysis import BlockMetadata, DefMetadata, TemplateMetadata
    from kida.environment import Environment
    from kida.nodes import Template as TemplateNode
    from kida.template.core import Template


def collect_def_metadata(ast: TemplateNode, template_name: str | None) -> dict[str, DefMetadata]:
    """Build component metadata from a parsed template without compiling it."""
    from kida.analysis.dependencies import DependencyWalker
    from kida.analysis.metadata import DefMetadata, DefParamInfo
    from kida.nodes.functions import Def, Slot

    def _collect_slots(body: object) -> tuple[list[str], bool]:
        named: list[str] = []
        has_default = False
        if isinstance(body, (list, tuple)):
            nodes_to_visit = list(body)
        else:
            nodes_to_visit = list(getattr(body, "body", [body]))
        while nodes_to_visit:
            node = nodes_to_visit.pop()
            if isinstance(node, Slot):
                if node.name == "default":
                    has_default = True
                else:
                    named.append(node.name)
            if not isinstance(node, Def):
                for attr in ("body", "else_", "empty", "fallback"):
                    children = getattr(node, attr, None)
                    if isinstance(children, (list, tuple)):
                        nodes_to_visit.extend(children)
                elif_ = getattr(node, "elif_", None)
                if elif_:
                    for _test, child_body in elif_:
                        nodes_to_visit.extend(child_body)
                cases = getattr(node, "cases", None)
                if cases:
                    for _pattern, _guard, child_body in cases:
                        nodes_to_visit.extend(child_body)
        return named, has_default

    result: dict[str, DefMetadata] = {}
    to_visit = list(ast.body)
    while to_visit:
        node = to_visit.pop()
        if isinstance(node, Def):
            n_defaults = len(node.defaults)
            n_params = len(node.params)
            params = tuple(
                DefParamInfo(
                    name=param.name,
                    annotation=param.annotation,
                    has_default=index >= (n_params - n_defaults),
                    is_required=index < (n_params - n_defaults),
                )
                for index, param in enumerate(node.params)
            )
            named_slots, has_default_slot = _collect_slots(node.body)
            result[node.name] = DefMetadata(
                name=node.name,
                template_name=template_name,
                lineno=node.lineno,
                params=params,
                slots=tuple(dict.fromkeys(named_slots)),
                has_default_slot=has_default_slot,
                depends_on=DependencyWalker().analyze(node),
                vararg=node.vararg,
                kwarg=node.kwarg,
            )
            continue
        for attr in ("body", "else_", "empty", "fallback"):
            children = getattr(node, attr, None)
            if isinstance(children, (list, tuple)):
                to_visit.extend(children)
        elif_ = getattr(node, "elif_", None)
        if elif_:
            for _test, child_body in elif_:
                to_visit.extend(child_body)
        cases = getattr(node, "cases", None)
        if cases:
            for _pattern, _guard, child_body in cases:
                to_visit.extend(child_body)
    return result


class TemplateIntrospectionMixin:
    """Mixin adding static analysis and introspection to Template.

    Requires the host class to define the following slots:
        _optimized_ast: TemplateNode | None
        _metadata_cache: TemplateMetadata | None
        _def_metadata_cache: dict[str, DefMetadata] | None
        _name: str | None
        _env_ref: weakref.ref[Environment]

    """

    if TYPE_CHECKING:
        _optimized_ast: TemplateNode | None
        _metadata_cache: TemplateMetadata | None
        _def_metadata_cache: dict[str, DefMetadata] | None
        _name: str | None
        _env_ref: weakref.ref[Environment]

    def block_metadata(self) -> dict[str, BlockMetadata]:
        """Get metadata about template blocks.

        Returns a mapping of block name -> BlockMetadata with:
        - depends_on: Context paths the block may access
        - is_pure: Whether output is deterministic
        - cache_scope: Recommended caching granularity
        - inferred_role: Heuristic classification

        Results are cached after first call.

        Returns empty dict if:
        - AST was not preserved (preserve_ast=False)
        - Template was loaded from bytecode cache without source

        Example:
            >>> meta = template.block_metadata()
            >>> nav = meta.get("nav")
            >>> if nav and nav.cache_scope == "site":
            ...     html = cache.get_or_render("nav", ...)

        Note:
            This is best-effort static analysis. Dependency sets
            are conservative (may over-approximate). Treat as hints.
        """
        if self._optimized_ast is None:
            return {}

        if self._metadata_cache is None:
            self._analyze()

        return self._metadata_cache.blocks if self._metadata_cache else {}

    def def_metadata(self) -> dict[str, DefMetadata]:
        """Get metadata about ``{% def %}`` components in this template.

        Returns a mapping of def name → DefMetadata with:
        - params: Parameter names, annotations, and defaults
        - slots: Named slots used in the def body
        - has_default_slot: Whether an unnamed ``{% slot %}`` exists
        - depends_on: Context paths read by the def body outside its params

        Results are cached after first call.

        Returns empty dict if AST was not preserved (preserve_ast=False).

        Note:
            ``depends_on`` is conservative and excludes declared parameters,
            loop locals, slot bindings, and other lexical locals.

        Example:
            >>> meta = template.def_metadata()
            >>> card = meta.get("card")
            >>> if card:
            ...     sig = ", ".join(p.name for p in card.params)
            ...     print(f"def card({sig})")
            ...     print(f"  slots: {card.slots}")
        """
        if self._optimized_ast is None:
            return {}

        if self._def_metadata_cache is None:
            self._analyze_defs()

        return self._def_metadata_cache or {}

    def list_defs(self) -> list[str]:
        """List all ``{% def %}`` names defined in this template.

        Returns:
            List of def names defined in this template.

        Example:
            >>> template.list_defs()
            ['card', 'button', 'badge']
        """
        return list(self.def_metadata().keys())

    def template_metadata(self, *, follow_extends: bool = False) -> TemplateMetadata | None:
        """Get full template metadata including inheritance info.

        Returns TemplateMetadata with:
        - name: Template identifier
        - extends: Parent template name (if any)
        - blocks: Mapping of block name -> BlockMetadata
        - top_level_depends_on: Context paths used outside blocks

        The parent named by ``{% extends %}`` is recorded and not loaded.
        Pass ``follow_extends=True`` to load that parent chain and place
        its blocks underneath this template's own blocks. Child blocks win
        when both define the same name.

        Returns None if AST was not preserved (preserve_ast=False or
        loaded from bytecode cache without source).

        Example:
            >>> meta = template.template_metadata()
            >>> if meta:
            ...     print(f"Extends: {meta.extends}")
            ...     print(f"All deps: {meta.all_dependencies()}")
        """
        if self._optimized_ast is None:
            return None

        if self._metadata_cache is None:
            self._analyze()

        meta = self._metadata_cache
        if meta is None or not follow_extends:
            return meta
        return overlay_metadata(metadata_chain(cast("Template", self), meta))

    def depends_on(self) -> frozenset[str]:
        """Get context paths this template reads from the outside.

        Convenience method combining all block dependencies and
        top-level dependencies. Names the template assigns itself
        (``{% let %}``, ``{% set %}``, loop targets, ``{% with %}``
        bindings, ``{% def %}`` parameters, and slot bindings) are
        omitted. A name read before it is assigned is still included.

        Returns empty frozenset if AST was not preserved.

        Example:
            >>> deps = template.depends_on()
            >>> print(f"Template requires: {deps}")
            Template requires: frozenset({'page.title', 'site.pages'})
        """
        meta = self.template_metadata()
        if meta is None:
            return frozenset()
        result: frozenset[str] = meta.all_dependencies()
        return result

    def dependencies(self) -> dict[str, list[str]]:
        """Get template dependency graph: extends, includes, embeds, imports.

        Returns a dict with keys "extends", "includes", "embeds", "imports",
        each mapping to a list of template names (string literals only).
        Dynamic template names (e.g. {{ var }}) are not included.

        Returns empty dict if AST was not preserved.

        Example:
            >>> deps = template.dependencies()
            >>> deps["extends"]
            ['base.html']
            >>> deps["includes"]
            ['nav.html', 'footer.html']
        """
        if self._optimized_ast is None:
            return {}

        from kida.nodes import Const, Embed, Extends, FromImport, Import, Include

        def _str_from_expr(expr: Any) -> str | None:
            if isinstance(expr, Const) and isinstance(expr.value, str):
                return expr.value
            return None

        def _walk(node: Any, out: dict[str, list[str]]) -> None:
            if isinstance(node, Extends):
                name = _str_from_expr(node.template)
                if name:
                    out.setdefault("extends", []).append(name)
            elif isinstance(node, Include):
                name = _str_from_expr(node.template)
                if name:
                    out.setdefault("includes", []).append(name)
            elif isinstance(node, Embed):
                name = _str_from_expr(node.template)
                if name:
                    out.setdefault("embeds", []).append(name)
                for block in getattr(node, "blocks", {}).values():
                    _walk(block, out)
            elif isinstance(node, (FromImport, Import)):
                name = _str_from_expr(node.template)
                if name:
                    out.setdefault("imports", []).append(name)

            for child in getattr(node, "body", []) or []:
                _walk(child, out)
            if hasattr(node, "extends") and node.extends is not None:
                _walk(node.extends, out)

        result: dict[str, list[str]] = {}
        _walk(self._optimized_ast, result)
        return result

    def required_context(self) -> frozenset[str]:
        """Get the set of context variable names this template requires.

        Returns top-level variable names (without dotted paths) that the
        template depends on. This is useful for checking whether a context
        dictionary provides all required variables before rendering.

        Returns empty frozenset if AST was not preserved.

        Example:
            >>> template.required_context()
            frozenset({'page', 'site', 'config'})
        """
        paths = self.depends_on()
        return frozenset(path.split(".")[0] for path in paths)

    def is_cacheable(self, block_name: str | None = None) -> bool:
        """Check if a block (or the whole template) can be safely cached.

        Args:
            block_name: Specific block to check. If None, returns True only
                if *all* blocks are cacheable.

        Returns:
            True if the target is pure and has a cacheable scope.

        Example:
            >>> template.is_cacheable("nav")
            True
            >>> template.is_cacheable()  # all blocks
            False
        """
        meta = self.template_metadata()
        if meta is None:
            return False

        if block_name is not None:
            block = meta.get_block(block_name)
            return block.is_cacheable() if block else False

        # All blocks must be cacheable
        if not meta.blocks:
            return False
        return all(block.is_cacheable() for block in meta.blocks.values())

    def validate_context(self, context: dict[str, Any]) -> list[str]:
        """Check a context dict for missing variables the template requires.

        Compares provided context keys against the template's dependency
        analysis to identify variables that the template references but
        are not present in the context. This catches missing variables
        *before* rendering, avoiding runtime UndefinedError.

        Note: This checks top-level variable names only. A template
        that accesses ``page.title`` requires ``page`` to be in context,
        but does not verify that ``page`` has a ``title`` attribute.

        Args:
            context: The context dictionary that would be passed to render().

        Returns:
            List of missing top-level variable names, sorted alphabetically.
            Empty list if all required variables are present or if AST
            was not preserved (no analysis available).

        Example:
            >>> tmpl = env.from_string("{{ title }} by {{ author.name }}")
            >>> tmpl.validate_context({"title": "Hello"})
            ['author']
            >>> tmpl.validate_context({"title": "Hello", "author": obj})
            []
        """
        required = self.required_context()
        if not required:
            return []

        # Merge with environment globals (they're always available)
        available = set(context.keys())
        env = self._env_ref()
        if env is not None:
            available |= env.globals.keys()

        missing = required - available
        return sorted(missing)

    def _analyze(self) -> None:
        """Perform static analysis and cache results."""
        # Avoid circular import at module level
        from kida.analysis import BlockAnalyzer, TemplateMetadata

        # A retained template and its replacement can both be analyzed.
        # Check the defining object, even when the cached name still matches.
        env_for_cache = self._env_ref()
        if env_for_cache is not None and self._name is not None:
            cached = env_for_cache._analysis_cache.get(self._name)
            if cached is not None and cached[0]() is self:
                self._metadata_cache = cached[1]
                return

        # Included templates are loaded so purity can see them. The
        # {% extends %} parent is not: that load is follow_extends=True.
        analyzer = BlockAnalyzer(template_resolver=self._resolve_analysis_template)
        if self._optimized_ast is None:
            return
        result = analyzer.analyze(self._optimized_ast)

        # Set template name from self. Blocks are only those defined here.
        self._metadata_cache = TemplateMetadata(
            name=self._name,
            extends=result.extends,
            blocks=dict(result.blocks),
            top_level_depends_on=result.top_level_depends_on,
        )

        if env_for_cache is not None and self._name is not None:
            env_for_cache._analysis_cache[self._name] = (
                ref(cast("Template", self)),
                self._metadata_cache,
            )

    def _resolve_analysis_template(
        self, name: str, lookup: Callable[..., Template] | None = None
    ) -> Template | None:
        """Load a related template for analysis, or None if it cannot be loaded."""
        from kida.exceptions import (
            TemplateNotFoundError,
            TemplateRuntimeError,
            TemplateSyntaxError,
        )

        env = self._env_ref()
        if env is None:
            return None
        try:
            included = (lookup or env.get_template)(name, caller=self._name)
        except TemplateNotFoundError, TemplateSyntaxError, TemplateRuntimeError, RuntimeError:
            return None
        if (
            hasattr(included, "_optimized_ast")
            and included._optimized_ast is not None
            and included._metadata_cache is None
        ):
            included._analyze()
        return included

    def _analyze_defs(self) -> None:
        """Walk the AST to extract DefMetadata for all {% def %} nodes."""
        if self._optimized_ast is None:
            return
        self._def_metadata_cache = collect_def_metadata(self._optimized_ast, self._name)


def metadata_chain(
    template: Template, meta: TemplateMetadata, lookup: Callable[..., Template] | None = None
) -> list[tuple[Template, TemplateMetadata]]:
    """Resolve one leaf-to-root snapshot, stopping at a missing parent or cycle."""
    chain = [(template, meta)]
    seen: set[str] = set()
    while meta.extends:
        identity = template.name if template.name is not None else f"id:{id(template)}"
        if identity in seen:
            break
        seen.add(identity)
        if lookup is None:
            env = template._env_ref()
            if env is None:
                break
            lookup = env._chain_lookup()
        parent = template._resolve_analysis_template(meta.extends, lookup)
        if parent is None or parent._metadata_cache is None:
            break
        template, meta = parent, parent._metadata_cache
        chain.append((template, meta))
    return chain


def overlay_metadata(chain: list[tuple[Template, TemplateMetadata]]) -> TemplateMetadata:
    """Merge once in declaration order, with the nearest definition winning."""
    leaf = chain[0][1]
    if len(chain) == 1:
        return leaf
    blocks: dict[str, BlockMetadata] = {}
    for _, meta in reversed(chain):
        blocks.update(meta.blocks)
    return type(leaf)(
        name=leaf.name,
        extends=leaf.extends,
        blocks=blocks,
        top_level_depends_on=leaf.top_level_depends_on,
    )
