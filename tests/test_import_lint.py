"""Import lint rules and strict warning promotion."""

from __future__ import annotations

import warnings
from pathlib import Path

import pytest

from kida import DictLoader, Environment, ErrorCode, TemplateSyntaxError
from kida.cli import main
from kida.diagnostics import (
    DiagnosticOptions,
    DiagnosticSeverity,
    diagnose_directory,
    diagnose_source,
)


def _warnings_for(source: str, *, loader_map: dict[str, str] | None = None) -> list:
    env = Environment(loader=DictLoader(loader_map or {"lib.html": "{% def greet() %}hi{% end %}"}))
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return list(env.from_string(source, name="page.html").warnings)


def test_duplicate_import_of_the_same_source_warns() -> None:
    found = _warnings_for(
        "{% from 'lib.html' import greet %}{% from 'lib.html' import greet as again %}{{ greet() }}"
    )
    codes = [warning.code for warning in found]
    assert ErrorCode.DUPLICATE_TEMPLATE_IMPORT in codes
    match = next(
        warning for warning in found if warning.code is ErrorCode.DUPLICATE_TEMPLATE_IMPORT
    )
    assert "lib.html" in match.message
    assert match.lineno == 1


def test_distinct_import_sources_are_silent() -> None:
    found = _warnings_for(
        "{% from 'lib.html' import greet %}{% from 'other.html' import wave %}",
        loader_map={
            "lib.html": "{% def greet() %}hi{% end %}",
            "other.html": "{% def wave() %}yo{% end %}",
        },
    )
    assert all(warning.code is not ErrorCode.DUPLICATE_TEMPLATE_IMPORT for warning in found)


def test_with_context_import_warns_without_justification() -> None:
    found = _warnings_for("{% from 'lib.html' import greet with context %}{{ greet() }}")
    match = next(warning for warning in found if warning.code is ErrorCode.WITH_CONTEXT_IMPORT)
    assert "with context" in match.message
    assert match.suggestion is not None
    assert "allow with context" in match.suggestion


def test_with_context_pragma_counts_as_justification() -> None:
    found = _warnings_for(
        "{# kida: allow with context #}\n"
        "{% from 'lib.html' import greet with context %}{{ greet() }}"
    )
    assert all(warning.code is not ErrorCode.WITH_CONTEXT_IMPORT for warning in found)


def test_with_context_noqa_on_the_same_line_is_accepted() -> None:
    found = _warnings_for(
        "{% from 'lib.html' import greet with context %} {# kida: noqa: K-WARN-005 #}{{ greet() }}"
    )
    assert all(warning.code is not ErrorCode.WITH_CONTEXT_IMPORT for warning in found)


def test_plain_import_without_context_is_silent() -> None:
    found = _warnings_for("{% from 'lib.html' import greet %}{{ greet() }}")
    assert all(warning.code is not ErrorCode.WITH_CONTEXT_IMPORT for warning in found)


def test_dead_override_block_still_reports_k_warn_003() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "base.html": "{% block body %}{% end %}",
                "page.html": "{% extends 'base.html' %}{% block bodyy %}x{% end %}",
            }
        )
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        found = env.get_template("page.html").warnings
    assert any(warning.code is ErrorCode.BLOCK_NOT_IN_PARENT for warning in found)


def test_strict_warnings_raise_on_k_warn() -> None:
    env = Environment(
        loader=DictLoader({"lib.html": "{% def greet() %}hi{% end %}"}),
        strict_warnings=True,
    )
    with pytest.raises(TemplateSyntaxError) as exc:
        env.from_string("{% from 'lib.html' import greet with context %}{{ greet() }}")
    assert exc.value.code is ErrorCode.WITH_CONTEXT_IMPORT


def test_kida_check_reports_new_import_warnings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (tmp_path / "lib.html").write_text("{% def greet() %}hi{% end %}", encoding="utf-8")
    (tmp_path / "page.html").write_text(
        "{% from 'lib.html' import greet %}\n{% from 'lib.html' import greet as again %}\n",
        encoding="utf-8",
    )
    assert main(["check", str(tmp_path)]) == 1
    err = capsys.readouterr().err
    assert "K-WARN-004" in err


def test_kida_check_strict_warnings_marks_k_warn_as_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "page.html").write_text(
        "{% let value = 1 %}\n{% if true %}\n{% set value = 2 %}\n{% end %}",
        encoding="utf-8",
    )
    assert main(["check", str(tmp_path), "--strict-warnings", "--format", "json"]) == 1
    payload = capsys.readouterr().out
    assert '"severity": "error"' in payload
    assert "K-WARN-002" in payload


def test_diagnose_source_reports_duplicate_imports() -> None:
    report = diagnose_source(
        "{% from 'lib.html' import greet %}{% from 'lib.html' import greet as again %}",
        name="page.html",
    )
    assert any(item.code == "K-WARN-004" for item in report.diagnostics)


def test_diagnose_directory_strict_warnings_promotes_severity(tmp_path: Path) -> None:
    (tmp_path / "page.html").write_text(
        "{% let value = 1 %}\n{% if true %}\n{% set value = 2 %}\n{% end %}",
        encoding="utf-8",
    )
    report = diagnose_directory(tmp_path, options=DiagnosticOptions(strict_warnings=True))
    warning = next(item for item in report.diagnostics if item.code == "K-WARN-002")
    assert warning.severity is DiagnosticSeverity.ERROR
