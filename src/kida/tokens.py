"""Public lexer vocabulary for Kida.

``Token`` and ``TokenType`` are the supported types for lexer output.
Import them from this module or from the package root::

    from kida.tokens import Token, TokenType

    token = Token(TokenType.NAME, "user", lineno=1, col_offset=5)

``kida._types`` re-exports the same objects so existing imports keep
working. Keyword and precedence tables stay in that private module.

Both types are immutable and safe to share across threads. ``Token`` is
a frozen slotted dataclass. ``TokenType.display_name`` is the text used
in syntax errors.
"""

from dataclasses import dataclass
from enum import Enum
from typing import final

__all__ = ["Token", "TokenType"]


class TokenType(Enum):
    """Classification of lexer tokens.

    Categories:
        - Delimiters: Block, variable, comment markers
        - Literals: Strings, numbers, booleans
        - Identifiers: Names, keywords
        - Operators: Arithmetic, comparison, logical
        - Punctuation: Parentheses, brackets, dots
        - Special: EOF, whitespace, data (raw text)

    """

    # Delimiters
    BLOCK_BEGIN = "block_begin"  # {%
    BLOCK_END = "block_end"  # %}
    VARIABLE_BEGIN = "variable_begin"  # {{
    VARIABLE_END = "variable_end"  # }}
    COMMENT_BEGIN = "comment_begin"  # {#
    COMMENT_END = "comment_end"  # #}

    # Raw text between template constructs
    DATA = "data"

    # Literals
    STRING = "string"
    INTEGER = "integer"
    FLOAT = "float"

    # Identifiers and keywords
    NAME = "name"

    # Operators
    ADD = "add"  # +
    SUB = "sub"  # -
    MUL = "mul"  # *
    DIV = "div"  # /
    FLOORDIV = "floordiv"  # //
    MOD = "mod"  # %
    POW = "pow"  # **

    # Comparison
    EQ = "eq"  # ==
    NE = "ne"  # !=
    LT = "lt"  # <
    LE = "le"  # <=
    GT = "gt"  # >
    GE = "ge"  # >=

    # Logical
    AND = "and"
    OR = "or"
    NOT = "not"

    # Membership & Identity
    IN = "in"
    NOT_IN = "not_in"
    IS = "is"
    IS_NOT = "is_not"

    # Assignment
    ASSIGN = "assign"  # =

    # Punctuation
    DOT = "dot"  # .
    COMMA = "comma"  # ,
    COLON = "colon"  # :
    PIPE = "pipe"  # |
    PIPELINE = "pipeline"  # |> (Kida-native)
    TILDE = "tilde"  # ~
    LPAREN = "lparen"  # (
    RPAREN = "rparen"  # )
    LBRACKET = "lbracket"  # [
    RBRACKET = "rbracket"  # ]
    LBRACE = "lbrace"  # {
    RBRACE = "rbrace"  # }

    # Modern syntax features (RFC: kida-modern-syntax-features)
    OPTIONAL_DOT = "optional_dot"  # ?.
    OPTIONAL_BRACKET = "optional_bracket"  # ?[
    OPTIONAL_PIPE = "optional_pipe"  # ?|
    NULLISH_COALESCE = "nullish_coalesce"  # ??
    NULLISH_ASSIGN = "nullish_assign"  # ??=
    SAFE_PIPELINE = "safe_pipeline"  # ?|>
    RANGE_INCLUSIVE = "range_inclusive"  # ..
    RANGE_EXCLUSIVE = "range_exclusive"  # ...

    # Special
    EOF = "eof"
    NEWLINE = "newline"
    WHITESPACE = "whitespace"

    @property
    def display_name(self) -> str:
        """Human-readable token name for error messages."""
        return _TOKEN_DISPLAY.get(self.value, self.value)


# Human-readable names for error messages (avoids parser jargon like "got sub")
_TOKEN_DISPLAY: dict[str, str] = {
    "block_begin": "'{%'",
    "block_end": "'%}'",
    "variable_begin": "'{{'",
    "variable_end": "'}}'",
    "comment_begin": "'{#'",
    "comment_end": "'#}'",
    "data": "data",
    "string": "string",
    "integer": "integer",
    "float": "float",
    "name": "identifier",
    "add": "'+' (plus)",
    "sub": "'-' (minus)",
    "mul": "'*'",
    "div": "'/'",
    "floordiv": "'//'",
    "mod": "'%'",
    "pow": "'**'",
    "eq": "'=='",
    "ne": "'!='",
    "lt": "'<'",
    "le": "'<='",
    "gt": "'>'",
    "ge": "'>='",
    "assign": "'='",
    "dot": "'.'",
    "comma": "','",
    "colon": "':'",
    "pipe": "'|'",
    "pipeline": "'|>'",
    "tilde": "'~'",
    "lparen": "'('",
    "rparen": "')'",
    "lbracket": "'['",
    "rbracket": "']'",
    "lbrace": "'{'",
    "rbrace": "'}'",
    "optional_dot": "'?.'",
    "optional_bracket": "'?['",
    "optional_pipe": "'?|'",
    "nullish_coalesce": "'??'",
    "nullish_assign": "'??='",
    "safe_pipeline": "'?|>'",
    "range_inclusive": "'..'",
    "range_exclusive": "'...'",
    "eof": "end of template",
    "newline": "newline",
    "whitespace": "whitespace",
}


@final
@dataclass(frozen=True, slots=True)
class Token:
    """A single token from the lexer.

    Attributes:
        type: Classification of this token
        value: The actual text/value of the token
        lineno: 1-based line number in source
        col_offset: 0-based column offset in source

    Immutable by design for thread-safety.

    Example:
            >>> token = Token(TokenType.NAME, "user", 1, 5)
            >>> token.type
        <TokenType.NAME: 'name'>
            >>> token.value
            'user'

    """

    type: TokenType
    value: str
    lineno: int
    col_offset: int

    def __repr__(self) -> str:
        return f"Token({self.type.name}, {self.value!r}, {self.lineno}:{self.col_offset})"
