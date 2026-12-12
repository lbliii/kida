"""Dependency analysis for template introspection.

Extracts context variable dependencies from AST expressions and blocks.
Produces a conservative superset — may include unused paths but never
excludes paths that are actually used.
"""

from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, cast

from kida.analysis.node_visitor import NodeVisitor
from kida.nodes import (
    Const,
    Def,
    FuncCall,
    Getattr,
    Getitem,
    Name,
    OptionalGetattr,
    OptionalGetitem,
    Slot,
    Tuple,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from kida.nodes import (
        AsyncFor,
        Autoescape,
        Await,
        BinOp,
        Block,
        BoolOp,
        Break,
        Cache,
        CallBlock,
        Capture,
        Compare,
        Concat,
        CondExpr,
        Continue,
        Data,
        Dict,
        Embed,
        Export,
        Extends,
        Filter,
        FilterBlock,
        For,
        FromImport,
        If,
        Import,
        Include,
        InlinedFilter,
        Let,
        List,
        ListComp,
        LoopVar,
        MarkSafe,
        Match,
        Node,
        NullCoalesce,
        Output,
        Pipeline,
        Range,
        Raw,
        Region,
        SafePipeline,
        Set,
        Slice,
        Spaceless,
        Template,
        Test,
        Trans,
        TransVar,
        Trim,
        UnaryOp,
        While,
        With,
        WithConditional,
    )


# Names that are always available (not context dependencies)
_BUILTIN_NAMES = frozenset(
    {
        # Python builtins commonly used in templates
        "range",
        "len",
        "str",
        "int",
        "float",
        "bool",
        "list",
        "dict",
        "set",
        "tuple",
        "min",
        "max",
        "sum",
        "abs",
        "round",
        "sorted",
        "reversed",
        "enumerate",
        "zip",
        "map",
        "filter",
        "any",
        "all",
        "hasattr",
        "getattr",
        "isinstance",
        "type",
        # Boolean/None literals
        "true",
        "false",
        "none",
        "True",
        "False",
        "None",
        # Kida builtins
        "loop",  # Loop context variable
    }
)


# def name → slot name → binding names introduced by {% slot let:name=expr %}
SlotBindingIndex = dict[str, dict[str, frozenset[str]]]


def index_slot_bindings(node: Node) -> SlotBindingIndex:
    """Map each {% def %} to the slot binding names it passes to callers.

    Call-site slot bodies receive those names as locals. The names are recorded
    here because the parser stores the call body without the ``let:`` list.
    """
    found: dict[str, dict[str, set[str]]] = {}

    def walk(current: Node) -> None:
        if isinstance(current, Def):
            bindings = _slot_bindings_in_def(current)
            if bindings:
                bucket = found.setdefault(current.name, {})
                for slot_name, names in bindings.items():
                    bucket.setdefault(slot_name, set()).update(names)
        for child in current.iter_child_nodes():
            walk(child)

    walk(node)
    return {
        def_name: {slot_name: frozenset(names) for slot_name, names in slots.items()}
        for def_name, slots in found.items()
    }


def _slot_bindings_in_def(defn: Def) -> dict[str, set[str]]:
    """Collect slot binding names declared directly on one def."""
    slots: dict[str, set[str]] = {}
    pending: list[Node] = list(defn.body)
    while pending:
        current = pending.pop()
        if isinstance(current, Def):
            continue
        if isinstance(current, Slot) and current.bindings:
            slots.setdefault(current.name, set()).update(name for name, _expr in current.bindings)
        pending.extend(child for child in current.iter_child_nodes() if not isinstance(child, Def))
    return slots


def _merge_slot_bindings(dest: SlotBindingIndex, src: SlotBindingIndex) -> None:
    """Union slot binding names into ``dest``."""
    for def_name, slots in src.items():
        bucket = dest.setdefault(def_name, {})
        for slot_name, names in slots.items():
            bucket[slot_name] = bucket.get(slot_name, frozenset()) | names


def _callee_name(expr: Node) -> str | None:
    """Return the static callee name of a call expression, if it has one."""
    if isinstance(expr, Name):
        return expr.name
    if isinstance(expr, FuncCall) and isinstance(expr.func, Name):
        return expr.func.name
    return None


@dataclass(slots=True)
class _DependencyState:
    """Mutable traversal state isolated to one analysis context."""

    scope_stack: list[set[str]]
    all_locals: set[str]
    dependencies: set[str]
    slot_bindings: SlotBindingIndex


class DependencyWalker(NodeVisitor):
    """Extract context variable dependencies from AST expressions.

    Walks the AST and collects all context paths (e.g., "page.title",
    "site.pages") that an expression or block may access.

    Produces a conservative superset: may include paths not actually
    used at runtime, but never excludes paths that are used.

    Thread-safe: ``analyze()`` stores traversal state in a ``ContextVar``, so
    one walker may be shared by concurrent threads or async tasks.

    Example:
            >>> walker = DependencyWalker()
            >>> deps = walker.analyze(block_node)
            >>> print(deps)
        frozenset({'site.pages', 'site.title'})

    Scope Handling:
        - Loop variables ({% for x in items %}) are excluded
        - With bindings ({% with expr as x %}) are excluded
        - Function arguments ({% def fn(x) %}) are excluded
        - Set/let/capture/import targets hide reads that occur after the
          assignment in the same scope
        - A read that occurs before the assignment is still a context read
        - Assignments inside a conditional or loop do not hide reads after
          that block, because the assignment may not run
        - Slot ``let:`` bindings are local to the slot body and to matching
          call-site slot content in the same template

    """

    def __init__(self) -> None:
        """Initialize a walker with context-local traversal state."""
        self._state: ContextVar[_DependencyState | None] = ContextVar(
            f"kida_dependency_walker_state_{id(self)}",
            default=None,
        )

    def analyze(
        self,
        node: Node,
        *,
        slot_bindings: SlotBindingIndex | None = None,
    ) -> frozenset[str]:
        """Analyze a node and return all context dependencies.

        Args:
            node: AST node to analyze (Block, Template, expression, etc.)
            slot_bindings: Slot locals from defs outside ``node``. When omitted,
                bindings are taken from defs inside ``node``.

        Returns:
            Frozen set of context paths (e.g., {"page.title", "site.pages"})
        """
        return self.analyze_many((node,), slot_bindings=slot_bindings)

    def analyze_many(
        self,
        nodes: Sequence[Node],
        *,
        slot_bindings: SlotBindingIndex | None = None,
    ) -> frozenset[str]:
        """Analyze sibling nodes with one shared scope.

        Assignments in an earlier sibling hide later reads. Separate
        ``analyze()`` calls do not share that scope.
        """
        if slot_bindings is None:
            indexed: SlotBindingIndex = {}
            for node in nodes:
                _merge_slot_bindings(indexed, index_slot_bindings(node))
            slot_bindings = indexed
        state = _DependencyState(
            scope_stack=[set()],
            all_locals=set(),
            dependencies=set(),
            slot_bindings=slot_bindings,
        )
        token = self._state.set(state)
        try:
            for node in nodes:
                self.visit(node)
            return frozenset(state.dependencies)
        finally:
            self._state.reset(token)

    def _state_for_call(self) -> _DependencyState:
        """Return this context's state, including for direct ``visit()`` use."""
        state = self._state.get()
        if state is None:
            state = _DependencyState(
                scope_stack=[set()],
                all_locals=set(),
                dependencies=set(),
                slot_bindings={},
            )
            self._state.set(state)
        return state

    def visit_Name(self, node: Name) -> None:  # noqa: N802
        """Handle variable reference."""
        name = node.name

        # Skip if it's a local variable (loop var, with binding, etc.)
        if self._is_local(name):
            return

        # Skip built-in names
        if name in _BUILTIN_NAMES:
            return

        # It's a context variable
        self._state_for_call().dependencies.add(name)

    def visit_Getattr(self, node: Getattr) -> None:  # noqa: N802
        """Handle attribute access: obj.attr"""
        path = self._build_path(node)
        if path:
            self._state_for_call().dependencies.add(path)
        else:
            # Couldn't build full path, visit children
            self.visit(node.obj)

    def visit_OptionalGetattr(self, node: OptionalGetattr) -> None:  # noqa: N802
        """Handle optional attribute access: obj?.attr"""
        # Same logic as regular getattr
        path = self._build_path(node)
        if path:
            self._state_for_call().dependencies.add(path)
        else:
            self.visit(node.obj)

    def visit_Getitem(self, node: Getitem) -> None:  # noqa: N802
        """Handle subscript access: obj[key]"""
        # We can only track static string keys
        if isinstance(node.key, Const) and isinstance(node.key.value, str):
            path = self._build_path(node)
            if path:
                self._state_for_call().dependencies.add(path)
                return

        # Dynamic key - track the base object and the key expression
        self.visit(node.obj)
        self.visit(node.key)

    def visit_OptionalGetitem(self, node: OptionalGetitem) -> None:  # noqa: N802
        """Handle optional subscript access: obj?[key]"""
        # Same logic as regular getitem
        if isinstance(node.key, Const) and isinstance(node.key.value, str):
            path = self._build_path(node)
            if path:
                self._state_for_call().dependencies.add(path)
                return

        self.visit(node.obj)
        self.visit(node.key)

    def visit_For(self, node: For | AsyncFor) -> None:  # noqa: N802
        """Handle for loop: push loop variable into scope."""
        # Visit the iterable (this IS a dependency)
        self.visit(node.iter)

        # Extract loop variables
        loop_vars = self._extract_targets(node.target)

        # Visit optional filter condition with loop var in scope
        test = getattr(node, "test", None)
        if test:
            self._push_scope(loop_vars | {"loop"})
            self.visit(test)
            self._pop_scope()

        # Push loop variable(s) into scope with implicit 'loop' variable
        self._push_scope(loop_vars | {"loop"})

        # Visit body with loop var in scope
        for child in node.body:
            self.visit(child)

        # Visit empty block (if any)
        empty = getattr(node, "empty", None)
        if empty:
            for child in empty:
                self.visit(child)

        # Pop scope
        self._pop_scope()

    def visit_AsyncFor(self, node: AsyncFor) -> None:  # noqa: N802
        """Handle async for loop (same as regular for)."""
        self.visit_For(node)

    def visit_While(self, node: While) -> None:  # noqa: N802
        """Handle while loop."""
        self.visit(node.test)
        self._push_scope(set())
        for child in node.body:
            self.visit(child)
        self._pop_scope()

    def visit_With(self, node: With) -> None:  # noqa: N802
        """Handle with block: {% with x = expr %}...{% end %}"""
        # Collect all bindings
        bindings = set()
        for name, value in node.targets:
            self.visit(value)  # Value expression IS a dependency
            bindings.add(name)

        # Push bindings into scope
        self._push_scope(bindings)

        # Visit body
        for child in node.body:
            self.visit(child)

        # Pop scope
        self._pop_scope()

    def visit_WithConditional(self, node: WithConditional) -> None:  # noqa: N802
        """Handle conditional with: {% with expr as target %}"""
        # Visit the expression (IS a dependency)
        self.visit(node.expr)

        # Extract targets and push into scope
        targets = self._extract_targets(node.target)
        self._push_scope(targets)

        # Visit body
        for child in node.body:
            self.visit(child)

        # Pop scope
        self._pop_scope()

    def visit_Def(self, node: Def) -> None:  # noqa: N802
        """Handle function definition: push args into scope."""
        # Visit defaults (outside function scope)
        for default in node.defaults:
            self.visit(default)

        # Push function parameter names into scope
        param_names = {p.name for p in node.params}
        if node.vararg is not None:
            param_names.add(node.vararg)
        if node.kwarg is not None:
            param_names.add(node.kwarg)
        self._push_scope(param_names)

        # Visit body
        for child in node.body:
            self.visit(child)

        self._pop_scope()

    def visit_Region(self, node: Region) -> None:  # noqa: N802
        """Handle region: push params into scope, visit body (same as def)."""
        # Visit defaults (outside region scope)
        for default in node.defaults:
            self.visit(default)

        # Push region parameter names into scope
        param_names = {p.name for p in node.params}
        if node.vararg is not None:
            param_names.add(node.vararg)
        if node.kwarg is not None:
            param_names.add(node.kwarg)
        self._push_scope(param_names)

        # Visit body
        for child in node.body:
            self.visit(child)

        self._pop_scope()

    def visit_Macro(self, node: Node) -> None:  # noqa: N802
        """Handle macro definition (same as def)."""
        self.visit_Def(cast("Def", node))

    def visit_Set(self, node: Set) -> None:  # noqa: N802
        """Handle set statement."""
        self.visit(node.value)
        targets = self._extract_targets(node.target)
        if node.coalesce:
            # ??= reads the current name and may leave it unchanged.
            self.visit(node.target)
            return
        self._bind(targets)

    def visit_Let(self, node: Let) -> None:  # noqa: N802
        """Handle let statement.

        ``{% let %}`` writes the template context, but only once the statement
        runs. Later reads in this same scope are not context reads. Reads
        before the statement, and reads outside a conditional or loop that
        contains it, still are.
        """
        self.visit(node.value)
        targets = self._extract_targets(node.name)
        if node.coalesce:
            self.visit(node.name)
            return
        self._bind(targets)

    def visit_Export(self, node: Export) -> None:  # noqa: N802
        """Handle export statement."""
        self.visit(node.value)
        # Export doesn't create a new scope

    def visit_Capture(self, node: Capture) -> None:  # noqa: N802
        """Handle capture block: {% capture name %}...{% end %}"""
        # Visit body
        for child in node.body:
            self.visit(child)

        # Visit filter if present
        filter_node = getattr(node, "filter", None)
        if filter_node:
            self.visit(filter_node)

        self._bind({node.name})

    def visit_Filter(self, node: Filter) -> None:  # noqa: N802
        """Handle filter expression."""
        # Visit the value being filtered
        self.visit(node.value)

        # Visit filter arguments
        for arg in node.args:
            self.visit(arg)

        for value in node.kwargs.values():
            self.visit(value)

    def visit_OptionalFilter(self, node: Filter) -> None:  # noqa: N802
        """Handle optional filter expression (same as regular filter)."""
        self.visit_Filter(node)

    def visit_Pipeline(self, node: Pipeline) -> None:  # noqa: N802
        """Handle pipeline expression: expr |> filter1 |> filter2"""
        # Visit the initial value
        self.visit(node.value)

        # Visit arguments in each pipeline step
        for _name, args, kwargs in node.steps:
            for arg in args:
                self.visit(arg)
            for value in kwargs.values():
                self.visit(value)

    def visit_SafePipeline(self, node: SafePipeline) -> None:  # noqa: N802
        """Handle safe pipeline expression (same as regular pipeline)."""
        self.visit_Pipeline(node)

    def visit_FuncCall(self, node: FuncCall) -> None:  # noqa: N802
        """Handle function call."""
        # Visit the function expression
        self.visit(node.func)

        # Visit arguments
        for arg in node.args:
            self.visit(arg)

        for value in node.kwargs.values():
            self.visit(value)

        # Handle *args and **kwargs
        dyn_args = getattr(node, "dyn_args", None)
        if dyn_args:
            self.visit(dyn_args)
        dyn_kwargs = getattr(node, "dyn_kwargs", None)
        if dyn_kwargs:
            self.visit(dyn_kwargs)

    def visit_NullCoalesce(self, node: NullCoalesce) -> None:  # noqa: N802
        """Handle null coalescing: a ?? b"""
        self.visit(node.left)
        self.visit(node.right)

    def visit_CondExpr(self, node: CondExpr) -> None:  # noqa: N802
        """Handle conditional expression: a if cond else b"""
        self.visit(node.test)
        self.visit(node.if_true)
        self.visit(node.if_false)

    def visit_BoolOp(self, node: BoolOp) -> None:  # noqa: N802
        """Handle boolean operations: a and b, a or b"""
        for value in node.values:
            self.visit(value)

    def visit_BinOp(self, node: BinOp) -> None:  # noqa: N802
        """Handle binary operations: a + b, a - b, etc."""
        self.visit(node.left)
        self.visit(node.right)

    def visit_UnaryOp(self, node: UnaryOp) -> None:  # noqa: N802
        """Handle unary operations: -a, not a"""
        self.visit(node.operand)

    def visit_Compare(self, node: Compare) -> None:  # noqa: N802
        """Handle comparisons: a < b < c"""
        self.visit(node.left)
        for comp in node.comparators:
            self.visit(comp)

    def visit_Range(self, node: Range) -> None:  # noqa: N802
        """Handle range literal: start..end or start...end"""
        self.visit(node.start)
        self.visit(node.end)
        if node.step:
            self.visit(node.step)

    def visit_Slice(self, node: Slice) -> None:  # noqa: N802
        """Handle slice expression: [start:stop:step]"""
        if node.start:
            self.visit(node.start)
        if node.stop:
            self.visit(node.stop)
        if node.step:
            self.visit(node.step)

    def visit_Concat(self, node: Concat) -> None:  # noqa: N802
        """Handle string concatenation: a ~ b ~ c"""
        for child in node.nodes:
            self.visit(child)

    def visit_List(self, node: List) -> None:  # noqa: N802
        """Handle list literal: [a, b, c]"""
        for item in node.items:
            self.visit(item)

    def visit_ListComp(self, node: ListComp) -> None:  # noqa: N802
        """Handle list comprehension: [expr for x in iterable if cond]

        The iterable is a context dependency. The target variable is local
        to the comprehension — elt and ifs must be visited with it in scope.
        """
        # Iterable is evaluated in the enclosing scope
        self.visit(node.iter)

        # Push comprehension variable(s) into scope
        loop_vars = self._extract_targets(node.target)
        self._push_scope(loop_vars)

        # Visit element expression and conditions with target in scope
        self.visit(node.elt)
        for if_expr in node.ifs:
            self.visit(if_expr)

        self._pop_scope()

    def visit_Tuple(self, node: Tuple) -> None:  # noqa: N802
        """Handle tuple literal: (a, b, c)"""
        for item in node.items:
            self.visit(item)

    def visit_Dict(self, node: Dict) -> None:  # noqa: N802
        """Handle dict literal: {a: b, c: d}"""
        for key in node.keys:
            self.visit(key)
        for value in node.values:
            self.visit(value)

    def visit_Test(self, node: Test) -> None:  # noqa: N802
        """Handle test expression: x is defined"""
        self.visit(node.value)
        for arg in node.args:
            self.visit(arg)
        for value in node.kwargs.values():
            self.visit(value)

    def visit_Match(self, node: Match) -> None:  # noqa: N802
        """Handle match statement."""
        if node.subject is not None:
            self.visit(node.subject)
        for pattern, guard, body in node.cases:
            self.visit(pattern)
            if guard:
                self.visit(guard)
            self._push_scope(set())
            for child in body:
                self.visit(child)
            self._pop_scope()

    def visit_Trans(self, node: Trans) -> None:  # noqa: N802
        """Handle trans block: walk variable expressions and count_expr."""
        for tv in node.variables:
            self.visit(tv)
        if node.count_expr is not None:
            self.visit(node.count_expr)

    def visit_TransVar(self, node: TransVar) -> None:  # noqa: N802
        """Handle trans variable binding: walk the expression."""
        self.visit(node.expr)

    def visit_Cache(self, node: Cache) -> None:  # noqa: N802
        """Handle cache block: {% cache key %}...{% end %}"""
        self.visit(node.key)
        if node.ttl:
            self.visit(node.ttl)
        for dep in node.depends:
            self.visit(dep)
        for child in node.body:
            self.visit(child)

    def visit_Include(self, node: Include) -> None:  # noqa: N802
        """Handle include statement."""
        self.visit(node.template)

    def visit_Import(self, node: Import) -> None:  # noqa: N802
        """Handle import statement."""
        self.visit(node.template)
        self._bind({node.target})

    def visit_FromImport(self, node: FromImport) -> None:  # noqa: N802
        """Handle from...import statement."""
        self.visit(node.template)
        self._bind({alias or name for name, alias in node.names})

    def visit_If(self, node: If) -> None:  # noqa: N802
        """Handle if statement.

        Each branch gets its own scope so an assignment that might not run
        does not hide a later read of the same name.
        """
        self.visit(node.test)
        self._visit_branch(node.body)
        self._visit_branch(node.else_)
        elif_ = getattr(node, "elif_", None)
        if elif_:
            for test, body in elif_:
                self.visit(test)
                self._visit_branch(body)

    def visit_Output(self, node: Output) -> None:  # noqa: N802
        """Handle output: {{ expr }}"""
        self.visit(node.expr)

    def visit_Block(self, node: Block) -> None:  # noqa: N802
        """Handle block: {% block name %}...{% end %}"""
        self._visit_branch(node.body)

    def visit_Extends(self, node: Extends) -> None:  # noqa: N802
        """Handle extends: {% extends 'base.html' %}"""
        self.visit(node.template)

    def visit_Template(self, node: Template) -> None:  # noqa: N802
        """Handle template root node."""
        if node.extends:
            self.visit(node.extends)
        for child in node.body:
            self.visit(child)

    def visit_FilterBlock(self, node: FilterBlock) -> None:  # noqa: N802
        """Handle filter block: {% filter upper %}...{% end %}"""
        self.visit(node.filter)
        for child in node.body:
            self.visit(child)

    def visit_CallBlock(self, node: CallBlock) -> None:  # noqa: N802
        """Handle call block: {% call name(args) %}body{% end %} with named slots."""
        self.visit(node.call)
        for arg in node.args:
            self.visit(arg)
        callee = _callee_name(node.call)
        bindings = self._state_for_call().slot_bindings.get(callee or "", {})
        for slot_name, slot_body in node.slots.items():
            self._push_scope(set(bindings.get(slot_name, ())))
            for child in slot_body:
                self.visit(child)
            self._pop_scope()

    def visit_Spaceless(self, node: Spaceless) -> None:  # noqa: N802
        """Handle spaceless block."""
        for child in node.body:
            self.visit(child)

    def visit_Autoescape(self, node: Autoescape) -> None:  # noqa: N802
        """Handle autoescape block."""
        for child in node.body:
            self.visit(child)

    def visit_Trim(self, node: Trim) -> None:  # noqa: N802
        """Handle trim block."""
        for child in node.body:
            self.visit(child)

    def visit_Embed(self, node: Embed) -> None:  # noqa: N802
        """Handle embed: {% embed 'card.html' %}...{% end %}"""
        self.visit(node.template)
        for block in node.blocks.values():
            self.visit(block)

    def visit_Await(self, node: Await) -> None:  # noqa: N802
        """Handle await expression."""
        self.visit(node.value)

    def visit_MarkSafe(self, node: MarkSafe) -> None:  # noqa: N802
        """Handle safe marker."""
        self.visit(node.value)

    def visit_InlinedFilter(self, node: InlinedFilter) -> None:  # noqa: N802
        """Handle inlined filter (optimization)."""
        self.visit(node.value)
        for arg in node.args:
            self.visit(arg)

    # Leaf nodes that don't need children visited
    def visit_Const(self, node: Const) -> None:  # noqa: N802
        """Constants have no dependencies."""

    def visit_Data(self, node: Data) -> None:  # noqa: N802
        """Static data has no dependencies."""

    def visit_Raw(self, node: Raw) -> None:  # noqa: N802
        """Raw blocks have no dependencies."""

    def visit_Slot(self, node: Slot) -> None:  # noqa: N802
        """Slot placeholder: binding expressions are reads; names are local."""
        for _name, expr in node.bindings:
            self.visit(expr)
        self._push_scope({name for name, _expr in node.bindings})
        for child in node.body:
            self.visit(child)
        self._pop_scope()

    def visit_Break(self, node: Break) -> None:  # noqa: N802
        """Break has no dependencies."""

    def visit_Continue(self, node: Continue) -> None:  # noqa: N802
        """Continue has no dependencies."""

    def visit_Do(self, node: Node) -> None:  # noqa: N802
        """Handle do statement."""
        expr = getattr(node, "expr", None)
        if expr is not None:
            self.visit(expr)

    def visit_LoopVar(self, node: LoopVar) -> None:  # noqa: N802
        """Loop variable access (loop.index, etc.) - no context deps."""

    def _build_path(self, node: Node) -> str | None:
        """Build dotted path from chained attribute/item access.

        Returns None if the path can't be determined statically
        (e.g., dynamic keys, local variables).
        """
        parts: list[str] = []
        current = node

        while True:
            match current:
                case Getattr() | OptionalGetattr():
                    parts.append(current.attr)
                    current = current.obj
                case Getitem():
                    # Only static string keys
                    if isinstance(current.key, Const) and isinstance(current.key.value, str):
                        parts.append(current.key.value)
                        current = current.obj
                    else:
                        return None  # Dynamic key
                case OptionalGetitem():
                    if isinstance(current.key, Const) and isinstance(current.key.value, str):
                        parts.append(current.key.value)
                        current = current.obj
                    else:
                        return None
                case Name():
                    name = current.name
                    # Check if root is local
                    if self._is_local(name):
                        return None  # Local var, not a context dep
                    if name in _BUILTIN_NAMES:
                        return None  # Built-in
                    parts.append(name)
                    break
                case _:
                    return None  # Can't determine statically

        parts.reverse()
        return ".".join(parts)

    def _extract_targets(self, node: Node) -> set[str]:
        """Extract variable names from assignment target."""
        match node:
            case Name():
                return {node.name}
            case Tuple():
                names: set[str] = set()
                for item in node.items:
                    names |= self._extract_targets(item)
                return names
            case _:
                return set()

    def _visit_branch(self, nodes: Sequence[Node]) -> None:
        """Visit a branch in its own scope so its assignments do not leak."""
        self._push_scope(set())
        for child in nodes:
            self.visit(child)
        self._pop_scope()

    def _bind(self, names: set[str]) -> None:
        """Hide later reads of names assigned in the current scope."""
        if not names:
            return
        state = self._state_for_call()
        if not state.scope_stack:
            return
        state.scope_stack[-1] |= names
        state.all_locals |= names

    def _push_scope(self, names: set[str]) -> None:
        """Push a new scope and update the flat locals set."""
        state = self._state_for_call()
        state.scope_stack.append(names)
        state.all_locals |= names

    def _pop_scope(self) -> None:
        """Pop the top scope and rebuild the flat locals set."""
        state = self._state_for_call()
        state.scope_stack.pop()
        # Rebuild flat set from remaining scopes
        state.all_locals = set().union(*state.scope_stack) if state.scope_stack else set()

    def _is_local(self, name: str) -> bool:
        """Check if a name is in local scope (O(1) via flat set)."""
        return name in self._state_for_call().all_locals
