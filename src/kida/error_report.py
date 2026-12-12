"""Machine-readable error reports for agents, checkers, and hosts.

``error_to_dict(exc)`` turns any Kida template error (lexer, parser, compile,
runtime, undefined, sandbox, template-not-found) into a JSON-serializable dict
with stable keys::

    {
      "schema": "kida.error/1",
      "code": "K-RUN-001",
      "type": "UndefinedError",
      "message": "Undefined variable 'titl' in v.html:2",
      "file": "v.html",
      "line": 2,
      "column": 7,
      "hint": "Did you mean 'titl2'?",
      "hints": [...],
      "excerpt": [{"line": 1, "text": "..."}, ...],
      "docs_url": "https://..."
    }

``line`` is 1-based and ``column`` is 0-based, matching Kida's diagnostic model.
Strings never contain ANSI color codes. The ``message`` is the plain, one-line
problem statement, not the multi-line human rendering.
"""

from __future__ import annotations

from typing import Any

ERROR_REPORT_SCHEMA = "kida.error/1"


def _strip(text: str) -> str:
    if "\x1b" not in text:
        return text
    from kida.environment.terminal import strip_colors

    return strip_colors(text)


def _lexer_code(message: str) -> str:
    from kida.exceptions import ErrorCode

    if message.startswith("Token limit"):
        return ErrorCode.TOKEN_LIMIT.value
    if message.startswith("Unclosed comment"):
        return ErrorCode.UNCLOSED_COMMENT.value
    if message.startswith("Unexpected end of template"):
        if "}}" in message:
            return ErrorCode.UNCLOSED_VARIABLE.value
        return ErrorCode.UNCLOSED_TAG.value
    return ErrorCode.SYNTAX_ERROR.value


def _excerpt(lines: Any) -> list[dict[str, Any]]:
    return [{"line": line, "text": text} for line, text in lines]


def error_to_dict(exc: BaseException) -> dict[str, Any]:
    """Return a JSON-serializable diagnostic dict for a Kida error.

    Non-Kida exceptions are reported with ``code`` ``None`` so callers can pass
    any exception without a type check.
    """
    from kida.exceptions import (
        TemplateError,
        TemplateNotFoundError,
        TemplateRuntimeError,
        TemplateSyntaxError,
        UndefinedError,
        build_source_snippet,
    )
    from kida.lexer import LexerError

    report: dict[str, Any] = {
        "schema": ERROR_REPORT_SCHEMA,
        "code": None,
        "type": type(exc).__name__,
        "message": _strip(str(exc)).strip(),
        "file": None,
        "line": None,
        "column": None,
        "hint": None,
        "hints": [],
        "excerpt": [],
        "docs_url": None,
    }

    if isinstance(exc, LexerError):
        report["code"] = _lexer_code(exc.message)
        report["message"] = exc.message
        report["file"] = getattr(exc, "filename", None)
        report["line"] = exc.lineno
        report["column"] = exc.col_offset
        report["hint"] = exc.suggestion
        if exc.source and exc.lineno:
            report["excerpt"] = _excerpt(
                build_source_snippet(exc.source, exc.lineno, column=exc.col_offset).lines
            )
    elif isinstance(exc, UndefinedError):
        report["code"] = exc.code.value if exc.code else None
        report["message"] = f"Undefined {exc.kind} '{exc.name}'"
        report["file"] = exc.template
        report["line"] = exc.lineno
        report["column"] = exc.source_snippet.column if exc.source_snippet else None
        hints = list(exc.diagnostic_hints())
        report["hints"] = hints
        report["hint"] = hints[0] if hints else None
        if exc.source_snippet:
            report["excerpt"] = _excerpt(exc.source_snippet.lines)
    elif isinstance(exc, TemplateSyntaxError):
        report["code"] = exc.code.value if exc.code else None
        report["message"] = exc.message
        report["file"] = exc.filename or exc.name
        report["line"] = exc.lineno
        report["column"] = exc.col_offset
        hint = getattr(exc, "suggestion", None)
        report["hint"] = hint
        if exc.source and exc.lineno:
            report["excerpt"] = _excerpt(
                build_source_snippet(exc.source, exc.lineno, column=exc.col_offset).lines
            )
    elif isinstance(exc, TemplateRuntimeError):
        report["code"] = exc.code.value if exc.code else None
        report["message"] = exc.message
        report["file"] = exc.template_name
        report["line"] = exc.lineno
        report["column"] = exc.source_snippet.column if exc.source_snippet else None
        report["hint"] = exc.suggestion
        if exc.source_snippet:
            report["excerpt"] = _excerpt(exc.source_snippet.lines)
    elif isinstance(exc, TemplateError):
        report["code"] = exc.code.value if exc.code else None
        hint = getattr(exc, "suggestion", None)
        report["hint"] = hint
        if isinstance(exc, TemplateNotFoundError):
            report["message"] = _strip(str(exc)).strip().splitlines()[0]
            name = getattr(exc, "name", None) or getattr(exc, "template_name", None)
            report["file"] = name
    else:
        report["message"] = _strip(str(exc)).strip().splitlines()[0] if str(exc).strip() else ""

    if report["hint"] and report["hint"] not in report["hints"]:
        report["hints"] = [report["hint"], *report["hints"]]
    code = getattr(exc, "code", None)
    docs = getattr(code, "docs_url", None)
    if docs:
        report["docs_url"] = docs
    for key in ("message", "hint"):
        if isinstance(report[key], str):
            report[key] = _strip(report[key])
    report["hints"] = [_strip(h) for h in report["hints"]]
    return report


def format_error_json(exc: BaseException, *, indent: int | None = 2) -> str:
    """Return ``error_to_dict(exc)`` as a JSON string."""
    import json

    return json.dumps(error_to_dict(exc), indent=indent, ensure_ascii=False)
