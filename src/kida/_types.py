"""Private parser tables, plus a compatibility re-export of lexer tokens.

``Token`` and ``TokenType`` are defined in :mod:`kida.tokens`. This module
re-exports those same objects so ``from kida._types import Token, TokenType``
keeps working. New code should import them from ``kida.tokens`` or from the
``kida`` package root.

``KEYWORDS`` and ``PRECEDENCE`` remain private parser tables.
"""

from kida.tokens import Token, TokenType

__all__ = ["KEYWORDS", "PRECEDENCE", "Token", "TokenType"]


# Keywords recognized by the parser
KEYWORDS = frozenset(
    {
        # Control flow
        "if",
        "elif",
        "else",
        "endif",
        "for",
        "endfor",
        "while",
        "endwhile",
        # Modern syntax features (RFC: kida-modern-syntax-features)
        "unless",
        "break",
        "continue",
        "spaceless",
        "endspaceless",
        "embed",
        "endembed",
        "by",  # For range step syntax: 1..10 by 2
        # Template structure
        "block",
        "endblock",
        "extends",
        "include",
        "import",
        "from",
        "macro",
        "endmacro",
        "call",
        "endcall",
        # Variables (Kida additions)
        "let",
        "set",
        "export",
        "promote",  # Alias for export — clearer "push to outer scope" semantics
        # Async (Kida native)
        "async",
        "await",
        # Logic
        "and",
        "or",
        "not",
        "in",
        "is",
        # Literals
        "true",
        "false",
        "none",
        # Filters/tests
        "with",
        "endwith",
        "filter",
        "endfilter",
        # Misc
        "raw",
        "endraw",
        "autoescape",
        "endautoescape",
        # Pattern matching (Kida-native)
        "match",
        "case",
        "endmatch",
        # Special
        "as",
        "recursive",
        "scoped",
        "required",
        "ignore",
        "missing",
    }
)


# Operator precedence (higher = binds tighter)
# Nullish coalesce has lowest precedence so: a or b ?? 'fallback' parses as (a or b) ?? 'fallback'
PRECEDENCE = {
    TokenType.NULLISH_COALESCE: 0,  # Lowest - below OR
    TokenType.OR: 1,
    TokenType.AND: 2,
    TokenType.NOT: 3,
    TokenType.IN: 4,
    TokenType.NOT_IN: 4,
    TokenType.IS: 4,
    TokenType.IS_NOT: 4,
    TokenType.EQ: 5,
    TokenType.NE: 5,
    TokenType.LT: 5,
    TokenType.LE: 5,
    TokenType.GT: 5,
    TokenType.GE: 5,
    TokenType.PIPE: 6,
    TokenType.PIPELINE: 6,  # Same precedence as PIPE
    TokenType.TILDE: 7,
    TokenType.ADD: 8,
    TokenType.SUB: 8,
    TokenType.MUL: 9,
    TokenType.DIV: 9,
    TokenType.FLOORDIV: 9,
    TokenType.MOD: 9,
    TokenType.POW: 10,
}
