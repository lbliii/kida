"""Find component names that one template binds more than once.

A template can bind a component name three ways: define it ({% def %} or
{% region %}), import it ({% from "x.html" import card %}), or import its module
under a name ({% import "x.html" as card %}). When two of these use the same
name, the later one silently replaces the earlier one at render time. That is
how a component defined in two files ends up rendering the wrong one.

This module is a pure AST pass. It loads no templates and has no Environment
dependency, so it is safe to run on every compile.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from kida.nodes.expressions import Const
from kida.nodes.functions import Def, Region
from kida.nodes.structure import FromImport, Globals, Import, Imports

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from kida.nodes.base import Node

__all__ = ["DefinitionSite", "DuplicateDefinition", "find_duplicate_definitions"]


@dataclass(frozen=True, slots=True)
class DefinitionSite:
    """One place a name is bound."""

    kind: str  # "def", "region", "from-import", "import"
    lineno: int
    source: str | None = None  # imported template name, for imports
    original: str | None = None  # name inside the imported template

    def describe(self) -> str:
        if self.kind == "from-import":
            return f"imported from '{self.source}' at line {self.lineno}"
        if self.kind == "import":
            return f"imported as a module from '{self.source}' at line {self.lineno}"
        return f"{{% {self.kind} %}} at line {self.lineno}"


@dataclass(frozen=True, slots=True)
class DuplicateDefinition:
    """A name bound twice in one template. The first site is the one that gets replaced."""

    name: str
    first: DefinitionSite
    second: DefinitionSite


def _scopes(body: Sequence[Node]) -> Iterator[Sequence[Node]]:
    """Yield the top-level body, plus the bodies of {% globals %} and {% imports %}."""
    yield body
    for node in body:
        if isinstance(node, (Globals, Imports)):
            yield from _scopes(node.body)


def _literal(node: object) -> str | None:
    template = getattr(node, "template", None)
    if isinstance(template, Const) and isinstance(template.value, str):
        return template.value
    return None


def _sites(scope: Sequence[Node]) -> Iterator[tuple[str, DefinitionSite]]:
    for node in scope:
        lineno = getattr(node, "lineno", 0) or 0
        if isinstance(node, Def):
            yield node.name, DefinitionSite("def", lineno)
        elif isinstance(node, Region):
            yield node.name, DefinitionSite("region", lineno)
        elif isinstance(node, FromImport):
            source = _literal(node)
            for original, alias in node.names:
                yield (
                    alias or original,
                    DefinitionSite("from-import", lineno, source or "<dynamic>", original),
                )
        elif isinstance(node, Import):
            yield node.target, DefinitionSite("import", lineno, _literal(node) or "<dynamic>")


def find_duplicate_definitions(ast: Node) -> list[DuplicateDefinition]:
    """Return every name bound twice in the same scope of the template AST.

    Importing the same component from the same template twice is not a
    duplicate: both bindings are identical.
    """
    found: list[DuplicateDefinition] = []
    for scope in _scopes(getattr(ast, "body", ())):
        seen: dict[str, DefinitionSite] = {}
        for name, site in _sites(scope):
            earlier = seen.get(name)
            if earlier is None:
                seen[name] = site
                continue
            same_import = (
                earlier.kind == site.kind == "from-import"
                and earlier.source == site.source
                and earlier.original == site.original
                and site.source != "<dynamic>"
            )
            if not same_import:
                found.append(DuplicateDefinition(name, earlier, site))
            seen[name] = site
    return found
