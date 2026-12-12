"""Operability: structured logging, diagnostic locations, color, and JSON errors."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest

from kida import Environment, FileSystemLoader
from kida.cli import main
from kida.error_report import ERROR_REPORT_SCHEMA, error_to_dict, format_error_json
from kida.lexer import LexerError


def _capture(caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG, logger="kida")


def test_logging_reports_compile_and_cache_without_data(
    caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    _capture(caplog)
    (tmp_path / "a.html").write_text("<p>{{ secret }}</p>", encoding="utf-8")
    env = Environment(loader=FileSystemLoader(str(tmp_path)))
    env.get_template("a.html").render(secret="TOP-SECRET-VALUE")
    env.get_template("a.html").render(secret="TOP-SECRET-VALUE")
    events = [(getattr(r, "kida_event", None), getattr(r, "result", None)) for r in caplog.records]
    assert ("cache", "miss") in events
    assert ("compile", None) in events
    assert ("cache", "hit") in events
    assert all("TOP-SECRET-VALUE" not in r.getMessage() for r in caplog.records)
    assert all("TOP-SECRET-VALUE" not in str(r.__dict__) for r in caplog.records)


def test_slow_render_logs_warning(
    caplog: pytest.LogCaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("KIDA_SLOW_RENDER_MS", "0.000001")
    caplog.set_level(logging.WARNING, logger="kida.render")
    Environment().from_string("{{ x }}", name="slow.html").render(x=1)
    slow = [r for r in caplog.records if getattr(r, "kida_event", None) == "slow_render"]
    assert slow and slow[0].levelno == logging.WARNING
    assert slow[0].template == "slow.html"  # type: ignore[attr-defined]


def test_logging_silent_by_default(capsys: pytest.CaptureFixture[str]) -> None:
    Environment().from_string("{{ x }}", name="q.html").render(x=1)
    captured = capsys.readouterr()
    assert captured.err == ""


def _raise(source: str, name: str = "page.html", **ctx: object) -> BaseException:
    try:
        Environment().from_string(source, name=name).render(**ctx)
    except Exception as exc:
        return exc
    raise AssertionError("expected an error")


SYNTAX_CASES = [
    ("<p>a</p>\n{% if a %}\n<p>b</p>\n", "ParseError"),
    ("<p>a</p>\n{{ 1 + }}\n", "ParseError"),
    ("<p>a</p>\n{# unclosed\n", "LexerError"),
    ("<p>a</p>\n{{ x | nope }}\n", "TemplateSyntaxError"),
    ("<p>a</p>\n{{ x is nope }}\n", "TemplateSyntaxError"),
]


RUNTIME_CASES = [
    ("<p>a</p>\n<h1>{{ titl }}</h1>\n", {"title": "x"}),
    ("<p>a</p>\n<p>{{ 1 // 0 }}</p>\n", {}),
]


@pytest.mark.parametrize(("source", "kind"), SYNTAX_CASES)
def test_compile_errors_name_the_template(source: str, kind: str) -> None:
    exc = _raise(source)
    assert type(exc).__name__ == kind
    report = error_to_dict(exc)
    assert report["file"] == "page.html"
    assert "page.html" in str(exc)
    # An unclosed block is reported at the end of the template.
    assert report["line"] == (4 if "{% if a %}" in source else 2)
    assert report["excerpt"], "compile errors should carry a source excerpt"
    assert "\x1b" not in str(exc)


def test_runtime_errors_carry_column_and_excerpt() -> None:
    exc = _raise("<p>a</p>\n<h1>{{ titl }}</h1>\n", title="x")
    report = error_to_dict(exc)
    assert report["file"] == "page.html"
    assert report["line"] == 2
    assert report["column"] == "<h1>{{ ".__len__()
    assert any(item["line"] == 2 for item in report["excerpt"])


def test_error_messages_have_no_ansi_when_stderr_is_not_a_tty(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # FORCE_COLOR is set in some agent environments; diagnostics must still be plain
    # when stderr is redirected.
    monkeypatch.setenv("FORCE_COLOR", "1")
    for source, ctx in [*[(s, {}) for s, _ in SYNTAX_CASES], *RUNTIME_CASES]:
        exc = _raise(source, **ctx)
        assert "\x1b" not in str(exc)
        compact = getattr(exc, "format_compact", None)
        if compact is not None:
            assert "\x1b" not in compact()


def test_error_dict_shape_and_json() -> None:
    exc = _raise("{{ titl }}", titl2=1)
    report = error_to_dict(exc)
    assert report["schema"] == ERROR_REPORT_SCHEMA
    for key in ("code", "message", "file", "line", "column", "hint"):
        assert key in report
    assert report["code"] == "K-RUN-001"
    assert report["hint"] == "Did you mean 'titl2'?"
    assert json.loads(format_error_json(exc)) == report


def test_lexer_error_has_stable_code() -> None:
    exc = _raise("{# open")
    assert isinstance(exc, LexerError)
    assert error_to_dict(exc)["code"] == "K-LEX-002"


def test_cli_render_json_errors(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    template = tmp_path / "j.html"
    template.write_text("<h1>{{ titl }}</h1>\n", encoding="utf-8")
    code = main(["render", str(template), "--data-str", '{"titl2": 1}', "--error-format", "json"])
    assert code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    payload = json.loads(captured.err)
    assert payload["code"] == "K-RUN-001"
    assert payload["line"] == 1
    assert payload["file"].endswith("j.html")


def test_cli_render_json_errors_for_syntax(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    template = tmp_path / "s.html"
    template.write_text("{% if a %}\n", encoding="utf-8")
    assert main(["render", str(template), "--error-format", "json"]) == 1
    payload = json.loads(capsys.readouterr().err)
    assert payload["code"] == "K-PAR-001"
    assert payload["hint"]
