"""Parser error handling for Kida.

Provides ParseError class with rich source context and suggestions.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, final

from kida.exceptions import ErrorCode, TemplateSyntaxError

if TYPE_CHECKING:
    from collections.abc import Sequence

    from kida.tokens import Token


JINJA2_TRAPS: dict[str, str] = {
    "macro": "Kida uses {% def %} for macros — {% def name(...) %}...{% end %} (supports caller() and named slots).",
    "endmacro": "Kida uses unified {% end %} for all blocks — {% def ... %}...{% end %}.",
    "namespace": "Kida has no namespace() — use {% let %} at template scope, or {% export x = ... %} to write to outer scope from inside a block.",
    "endset": "Kida uses unified {% end %} for block-capture. Prefer {% capture x %}...{% end %} or {% let x %}...{% end %}.",
    "fill": "Kida has no {% fill %} tag — use {% slot name %}...{% end %} inside a {% call %} block.",
    "endfill": "Kida has no {% fill %}/{% endfill %} — use {% slot name %}...{% end %} inside a {% call %} block.",
}


@final
@dataclass(frozen=True, slots=True)
class TagShapeTrap:
    """A misuse of a known tag, matched by tag name plus a token shape.

    ``JINJA2_TRAPS`` only fires for unknown keywords. A valid tag such as
    ``include`` needs a sibling table so ``{% include "x.html", tool=value %}``
    can explain the component-call form without changing valid includes.
    """

    tag: str
    shape: str
    code: ErrorCode
    message: str


INCLUDE_KEYWORD_ARGUMENTS = TagShapeTrap(
    tag="include",
    shape="keyword_arguments",
    code=ErrorCode.UNSUPPORTED_SYNTAX,
    message="include does not take arguments",
)

# Keyed by (tag, shape). Lookup is the contract; do not special-case the
# message at the call site.
TAG_SHAPE_TRAPS: dict[tuple[str, str], TagShapeTrap] = {
    (INCLUDE_KEYWORD_ARGUMENTS.tag, INCLUDE_KEYWORD_ARGUMENTS.shape): INCLUDE_KEYWORD_ARGUMENTS,
}


def quote_kida_string(value: str) -> str:
    """Return ``value`` as a Kida double-quoted string literal."""
    escaped = (
        value.replace("\\", "\\\\").replace('"', '\\"').replace("\r", "\\r").replace("\n", "\\n")
    )
    return f'"{escaped}"'


def include_keyword_argument_suggestion(
    template: str | None,
    arg_names: Sequence[str],
) -> str:
    """Suggest ``{% from %}`` plus a call for an include that passes arguments.

    The parser does not load the included template, so the component name is
    the placeholder ``<component>``. ``kida components --json`` supplies the
    real name in the ``import`` and ``call`` fields. ``...`` is a placeholder
    for a value, not the Kida exclusive-range token.
    """
    quoted = '"<template>"' if template is None else quote_kida_string(template)
    call_args = ", ".join(f"{name}=..." for name in arg_names) if arg_names else "..."
    return (
        "Kida components are {% def %} blocks. Import and call: "
        f"{{% from {quoted} import <component> %}} then "
        f"{{{{ <component>({call_args}) }}}}. "
        "Replace <component> with the {% def %} name and each ... with a value. "
        "`kida components --json` includes ready-to-paste import and call fields. "
        "include shares the current context; set variables with {% let %} first "
        "if you need to pass values."
    )


# Appended to suggestions for bulk end-tag mismatches (extra, mismatched, or
# orphan end tags). Points agents doing multi-file migrations at `kida check`
# so they stop discovering errors one rendered route at a time.
BULK_CHECK_TIP: str = (
    "Tip: run `kida check <templates-dir> --strict` to surface every "
    "end-tag mismatch across the directory in one pass, instead of "
    "discovering them one rendered page at a time."
)


class ParseError(TemplateSyntaxError):
    """Parser error with rich source context.

    Inherits from TemplateSyntaxError to ensure consistent exception handling.
    Displays errors with source code snippets and visual pointers,
    matching the format used by the lexer for consistency.

    """

    def __init__(
        self,
        message: str,
        token: Token,
        source: str | None = None,
        filename: str | None = None,
        suggestion: str | None = None,
        code: ErrorCode | None = None,
    ):
        self.token = token
        self.suggestion = suggestion
        self._col_offset = token.col_offset
        self.code = code if code is not None else ErrorCode.UNEXPECTED_TOKEN
        # Initialize parent with TemplateSyntaxError signature
        # Note: we override _format_message so the formatted output comes from there
        super().__init__(message, token.lineno, filename, filename)
        # Restore source after parent initialization, then rebuild the stored
        # exception message so str(ParseError) includes source context.
        self.source = source
        self.args = (self._format_message(),)

    def _format_message(self) -> str:
        """Override parent's formatting with rich source context."""
        return self._format()

    @property
    def col_offset(self) -> int:
        """Column offset where the error occurred (0-based)."""
        return self._col_offset

    @col_offset.setter
    def col_offset(self, value: int | None) -> None:
        """Allow parent __init__ to set col_offset without clobbering token value."""
        if value is not None:
            self._col_offset = value

    def _format(self) -> str:
        """Format error with source context like Rust/modern compilers."""
        # Header with Kida branding and error code
        location = self.filename or "<template>"
        code_str = self.code.value if self.code else "K-PAR-001"
        header = (
            f"Kida Parse Error [{code_str}]: {self.message}\n"
            f"  --> {location}:{self.token.lineno}:{self.token.col_offset}"
        )

        # Source context (if available)
        if self.source:
            lines = self.source.splitlines()
            if 0 < self.token.lineno <= len(lines):
                error_line = lines[self.token.lineno - 1]
                # Create pointer to error location
                pointer = " " * self.token.col_offset + "^"

                # Build the error display
                line_num = self.token.lineno
                msg = f"""
{header}
   |
{line_num:>3} | {error_line}
   | {pointer}"""
            else:
                msg = f"\n{header}"
        else:
            # Fallback without source
            msg = f"\n{header}"

        # Add suggestion if available
        if self.suggestion:
            msg += f"\n\nSuggestion: {self.suggestion}"

        # Add docs URL
        if self.code:
            msg += f"\n\nDocs: {self.code.docs_url}"

        return msg
