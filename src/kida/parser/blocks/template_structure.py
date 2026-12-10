"""Template structure block parsing for Kida parser.

Provides mixin for parsing template structure statements (block, extends, include, from_import).

Uses inline TYPE_CHECKING declarations for host attributes.
See: docs/design/rfc-mixin-protocol-typing.md
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from kida.exceptions import ErrorCode
from kida.nodes import (
    Block,
    BlockModifier,
    Const,
    Extends,
    FromImport,
    Globals,
    Import,
    Imports,
    Include,
    TemplateContext,
)
from kida.tokens import Token, TokenType

if TYPE_CHECKING:
    from collections.abc import Sequence

    from kida.nodes import Expr, Node
    from kida.parser.errors import ParseError

from kida.parser.blocks.core import BlockStackMixin


class TemplateStructureBlockParsingMixin(BlockStackMixin):
    """Mixin for parsing template structure blocks.

    Host attributes and cross-mixin dependencies are declared via inline
    TYPE_CHECKING blocks. Inherits block stack management from BlockStackMixin.

    """

    # ─────────────────────────────────────────────────────────────────────────
    # Host attributes and cross-mixin dependencies (type-check only)
    # ─────────────────────────────────────────────────────────────────────────
    if TYPE_CHECKING:
        # Host attributes (from Parser.__init__)
        _tokens: Sequence[Token]
        _pos: int
        _block_stack: list[tuple[str, int, int]]

        # From TokenNavigationMixin (ParserCoreProtocol members)
        @property
        def _current(self) -> Token: ...
        def _peek(self, offset: int = 0) -> Token: ...
        def _advance(self) -> Token: ...
        def _expect(self, token_type: TokenType) -> Token: ...
        def _match(self, *types: TokenType) -> bool: ...
        def _error(
            self,
            message: str,
            token: Token | None = None,
            suggestion: str | None = None,
            code: ErrorCode | None = None,
        ) -> ParseError: ...

        # From StatementParsingMixin
        def _parse_body(self, stop_on_continuation: bool = False) -> list[Node]: ...

        # From ExpressionParsingMixin
        def _parse_expression(self) -> Expr: ...

    def _parse_template_context(self) -> TemplateContext:
        """Parse {% template name: Type, name: Type, ... %}.

        Type declarations for template context variables. Used by the
        type checker (``kida check --typed``) to validate that templates
        receive the expected variables.

        Example::

            {% template page: Page, site: Site %}
            {% template items: list, count: int %}
        """
        start = self._advance()  # consume 'template'

        declarations: list[tuple[str, str]] = []
        while self._current.type == TokenType.NAME:
            name = self._advance().value
            self._expect(TokenType.COLON)
            if self._current.type != TokenType.NAME:
                raise self._error("Expected type name after ':'")
            type_name = self._advance().value
            declarations.append((name, type_name))
            if not self._match(TokenType.COMMA):
                break
            self._advance()  # consume ','

        self._expect(TokenType.BLOCK_END)
        return TemplateContext(
            lineno=start.lineno,
            col_offset=start.col_offset,
            declarations=tuple(declarations),
        )

    def _parse_block_modifiers(self, *, allow_condition: bool) -> tuple[BlockModifier, ...]:
        """Parse ordered ``name=literal`` metadata before a block tag closes."""
        modifiers: list[BlockModifier] = []
        seen: set[str] = set()

        while self._current.type == TokenType.NAME:
            if (
                allow_condition
                and self._current.value == "if"
                and self._peek(1).type != TokenType.ASSIGN
            ):
                break

            name_token = self._advance()
            if self._current.type != TokenType.ASSIGN:
                raise self._error(
                    f"Block modifier '{name_token.value}' must use name=value syntax",
                    token=name_token,
                    suggestion=(f'Assign a literal scalar: {name_token.value}="value"'),
                    code=ErrorCode.UNSUPPORTED_SYNTAX,
                )
            self._advance()  # consume '='

            if name_token.value in seen:
                raise self._error(
                    f"Duplicate block modifier: '{name_token.value}'",
                    token=name_token,
                    suggestion="Remove the duplicate modifier; each name may appear once.",
                )

            value = self._parse_block_modifier_literal(name_token.value)
            seen.add(name_token.value)
            modifiers.append(
                BlockModifier(
                    lineno=name_token.lineno,
                    col_offset=name_token.col_offset,
                    name=name_token.value,
                    value=value,
                )
            )

        return tuple(modifiers)

    def _parse_block_modifier_literal(self, name: str) -> str | int | float | bool | None:
        """Parse one scalar literal without accepting runtime expressions."""
        token = self._current

        if token.type == TokenType.STRING:
            self._advance()
            return token.value
        if token.type == TokenType.INTEGER:
            self._advance()
            return int(token.value)
        if token.type == TokenType.FLOAT:
            self._advance()
            return float(token.value)
        if token.type == TokenType.SUB and self._peek(1).type in (
            TokenType.INTEGER,
            TokenType.FLOAT,
        ):
            self._advance()
            number = self._advance()
            if number.type == TokenType.INTEGER:
                return -int(number.value)
            return -float(number.value)
        if token.type == TokenType.NAME:
            if token.value in ("True", "true"):
                self._advance()
                return True
            if token.value in ("False", "false"):
                self._advance()
                return False
            if token.value in ("None", "none"):
                self._advance()
                return None

        raise self._error(
            f"Block modifier '{name}' requires a literal scalar value",
            token=token,
            suggestion="Use a string, number, boolean, or None; runtime expressions are not allowed.",
            code=ErrorCode.UNSUPPORTED_SYNTAX,
        )

    def _parse_block_tag(self) -> Block:
        """Parse {% block name [if expr] %}...{% end %} or {% endblock %}.

        The optional ``if expr`` guard causes the block to be skipped
        during full render when the expression is falsy.
        """
        start = self._advance()  # consume 'block'
        self._push_block("block", start)

        if self._current.type != TokenType.NAME:
            raise self._error("Expected block name")
        name = self._advance().value

        # Detect hyphen in block name (e.g. {% block settings-status %})
        if self._current.type == TokenType.SUB:
            self._advance()  # consume '-'
            suffix = self._current.value if self._current.type == TokenType.NAME else "..."
            raise self._error(
                f"Invalid block name: '{name}-{suffix}' contains a hyphen",
                suggestion=(
                    f"Block names must be valid identifiers (no hyphens). "
                    f"Use underscores: {{% block {name}_{suffix} %}}"
                ),
                code=ErrorCode.INVALID_IDENTIFIER,
            )

        modifiers: tuple[BlockModifier, ...] = ()
        condition: Expr | None = None
        if self._current.type == TokenType.NAME:
            if self._current.value == "if" and self._peek(1).type != TokenType.ASSIGN:
                self._advance()  # consume 'if'
                condition = self._parse_expression()
            else:
                modifiers = self._parse_block_modifiers(allow_condition=True)

                # Optional condition after modifiers
                if self._current.type == TokenType.NAME and self._current.value == "if":
                    self._advance()  # consume 'if'
                    condition = self._parse_expression()

        self._expect(TokenType.BLOCK_END)
        body = self._parse_body()

        # Consume end tag
        self._consume_end_tag("block")

        return Block(
            lineno=start.lineno,
            col_offset=start.col_offset,
            name=name,
            body=tuple(body),
            condition=condition,
            modifiers=modifiers,
        )

    def _parse_globals_tag(self) -> Globals:
        """Parse {% globals %}...{% end %} — setup block for render_block().

        The globals block defines macros and variables that are available during
        both full render() and render_block(). This solves the problem of macros
        defined in base templates being invisible during fragment rendering.

        Only one {% globals %} block is allowed per template.
        """
        start = self._advance()  # consume 'globals'
        self._push_block("globals", start)

        self._expect(TokenType.BLOCK_END)
        body = self._parse_body()

        # Consume end tag
        self._consume_end_tag("globals")

        return Globals(
            lineno=start.lineno,
            col_offset=start.col_offset,
            body=tuple(body),
        )

    def _parse_imports_tag(self) -> Imports:
        """Parse {% imports %}...{% end %} — intent-revealing imports for fragments.

        Same semantics as {% globals %} but signals: these are imports for
        fragment/block scope. Compiles to _globals_setup.
        """
        start = self._advance()  # consume 'imports'
        self._push_block("imports", start)

        self._expect(TokenType.BLOCK_END)
        body = self._parse_body()

        # Consume end tag
        self._consume_end_tag("imports")

        return Imports(
            lineno=start.lineno,
            col_offset=start.col_offset,
            body=tuple(body),
        )

    def _parse_fragment_tag(self) -> Block:
        """Parse {% fragment name %}...{% end %} — fragment-only block.

        Fragment blocks are skipped during full template render() and only
        rendered when explicitly requested via render_block(). This avoids
        UndefinedError for blocks whose variables are only provided during
        fragment rendering (e.g., htmx OOB swaps, SSE partials).
        """
        start = self._advance()  # consume 'fragment'
        self._push_block("fragment", start)

        if self._current.type != TokenType.NAME:
            raise self._error("Expected fragment block name")
        name = self._advance().value

        # Detect hyphen in fragment name
        if self._current.type == TokenType.SUB:
            self._advance()  # consume '-'
            suffix = self._current.value if self._current.type == TokenType.NAME else "..."
            raise self._error(
                f"Invalid fragment name: '{name}-{suffix}' contains a hyphen",
                suggestion=(
                    f"Fragment names must be valid identifiers (no hyphens). "
                    f"Use underscores: {{% fragment {name}_{suffix} %}}"
                ),
                code=ErrorCode.INVALID_IDENTIFIER,
            )

        modifiers: tuple[BlockModifier, ...] = ()
        if self._current.type == TokenType.NAME:
            modifiers = self._parse_block_modifiers(allow_condition=False)

        self._expect(TokenType.BLOCK_END)
        body = self._parse_body()

        # Consume end tag
        self._consume_end_tag("fragment")

        return Block(
            lineno=start.lineno,
            col_offset=start.col_offset,
            name=name,
            body=tuple(body),
            fragment=True,
            modifiers=modifiers,
        )

    def _parse_extends(self) -> Extends:
        """Parse {% extends "base.html" %}."""
        start = self._advance()  # consume 'extends'
        template = self._parse_expression()
        self._expect(TokenType.BLOCK_END)

        return Extends(
            lineno=start.lineno,
            col_offset=start.col_offset,
            template=template,
        )

    def _parse_include(self) -> Include:
        """Parse {% include "partial.html" [with context] [ignore missing] %}."""
        start = self._advance()  # consume 'include'
        template = self._parse_expression()

        with_context = True
        ignore_missing = False

        # Parse optional modifiers. A following `name=` is a keyword argument,
        # not a modifier, even when the name is `with`, `without`, or `ignore`.
        while self._current.type == TokenType.NAME and self._peek(1).type != TokenType.ASSIGN:
            keyword = self._current.value
            if keyword == "with":
                self._advance()  # consume 'with'
                if self._current.type == TokenType.NAME and self._current.value == "context":
                    self._advance()  # consume 'context'
                    with_context = True
                elif self._current.type == TokenType.NAME:
                    # Detected Jinja2 "with var=value" pattern
                    raise self._error(
                        'Jinja2\'s "include with var=value" syntax is not supported',
                        suggestion=(
                            "In Kida, set variables before the include:\n"
                            "  {% let var = value %}\n"
                            "  {% include 'template.html' %}"
                        ),
                    )
                else:
                    raise self._error(
                        "Expected 'context' after 'with'",
                        suggestion=(
                            "Use '{% include \"template.html\" with context %}' "
                            "or just '{% include \"template.html\" %}'"
                        ),
                    )
            elif keyword == "without":
                self._advance()  # consume 'without'
                if self._current.type == TokenType.NAME and self._current.value == "context":
                    self._advance()  # consume 'context'
                    with_context = False
                else:
                    raise self._error(
                        "Expected 'context' after 'without'",
                        suggestion="Use '{% include \"template.html\" without context %}'",
                    )
            elif keyword == "ignore":
                self._advance()  # consume 'ignore'
                if self._current.type == TokenType.NAME and self._current.value == "missing":
                    self._advance()  # consume 'missing'
                    ignore_missing = True
                else:
                    raise self._error(
                        "Expected 'missing' after 'ignore'",
                        suggestion="Use '{% include \"template.html\" ignore missing %}'",
                    )
            else:
                break

        if self._include_has_keyword_arguments():
            self._raise_include_keyword_arguments(template)

        self._expect(TokenType.BLOCK_END)

        return Include(
            lineno=start.lineno,
            col_offset=start.col_offset,
            template=template,
            with_context=with_context,
            ignore_missing=ignore_missing,
        )

    def _include_has_keyword_arguments(self) -> bool:
        """True when the include tag continues with comma or ``name=`` arguments."""
        if self._current.type == TokenType.COMMA:
            return True
        return self._current.type == TokenType.NAME and self._peek(1).type == TokenType.ASSIGN

    def _raise_include_keyword_arguments(self, template: Expr) -> None:
        """Reject Jinja-style include arguments and point at ``{% from %}``."""
        from kida.parser.errors import (
            TAG_SHAPE_TRAPS,
            include_keyword_argument_suggestion,
        )

        error_token = self._current
        arg_names = self._collect_include_argument_names()
        literal = None
        if isinstance(template, Const) and isinstance(template.value, str):
            literal = template.value
        trap = TAG_SHAPE_TRAPS[("include", "keyword_arguments")]
        raise self._error(
            trap.message,
            token=error_token,
            suggestion=include_keyword_argument_suggestion(literal, arg_names),
            code=trap.code,
        )

    def _collect_include_argument_names(self) -> list[str]:
        """Collect ``name=`` tokens leniently until the block tag closes."""
        names: list[str] = []
        seen: set[str] = set()
        while self._current.type not in (TokenType.BLOCK_END, TokenType.EOF):
            if (
                self._current.type == TokenType.NAME
                and self._peek(1).type == TokenType.ASSIGN
                and self._current.value not in seen
            ):
                names.append(self._current.value)
                seen.add(self._current.value)
            self._advance()
        return names

    def _parse_import(self) -> Import:
        """Parse {% import "template.html" as f [with context] %}."""
        start = self._advance()  # consume 'import'

        template = self._parse_expression()

        # Expect 'as'
        if self._current.type != TokenType.NAME or self._current.value != "as":
            raise self._error("Expected 'as' after template name in import")
        self._advance()  # consume 'as'

        if self._current.type != TokenType.NAME:
            raise self._error("Expected alias name for import")
        target = self._advance().value

        with_context = False
        if self._current.type == TokenType.NAME and self._current.value == "with":
            self._advance()  # consume 'with'
            if self._current.type == TokenType.NAME and self._current.value == "context":
                self._advance()  # consume 'context'
                with_context = True
            else:
                raise self._error("Expected 'context' after 'with'")

        self._expect(TokenType.BLOCK_END)

        return Import(
            lineno=start.lineno,
            col_offset=start.col_offset,
            template=template,
            target=target,
            with_context=with_context,
        )

    def _parse_from_import(self) -> FromImport:
        """Parse {% from "template.html" import name1, name2 as alias %}."""
        start = self._advance()  # consume 'from'

        template = self._parse_expression()

        # Expect 'import'
        if self._current.type != TokenType.NAME or self._current.value != "import":
            raise self._error("Expected 'import' after template name")
        self._advance()  # consume 'import'

        # Parse imported names
        names: list[tuple[str, str | None]] = []
        with_context = False

        while True:
            if self._current.type != TokenType.NAME:
                raise self._error("Expected name to import")
            name = self._advance().value

            # Check for alias
            alias: str | None = None
            if self._current.type == TokenType.NAME and self._current.value == "as":
                self._advance()  # consume 'as'
                if self._current.type != TokenType.NAME:
                    raise self._error("Expected alias name")
                alias = self._advance().value

            names.append((name, alias))

            # Check for comma or end
            if self._match(TokenType.COMMA):
                self._advance()
            elif self._current.type == TokenType.NAME and self._current.value == "with":
                self._advance()  # consume 'with'
                if self._current.type == TokenType.NAME and self._current.value == "context":
                    self._advance()  # consume 'context'
                    with_context = True
                break
            elif self._match(TokenType.BLOCK_END):
                break
            else:
                break

        self._expect(TokenType.BLOCK_END)

        return FromImport(
            lineno=start.lineno,
            col_offset=start.col_offset,
            template=template,
            names=tuple(names),
            with_context=with_context,
        )
