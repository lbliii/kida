"""K-WARN-003 dead-override analysis is shared by compile and check."""

from __future__ import annotations

import threading
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from kida import DictLoader, Environment, ErrorCode, FileSystemLoader, TemplateSyntaxError
from kida.cli import main
from kida.diagnostics import DiagnosticOptions, diagnose_directory, diagnose_source

PARENT = "{% block title %}{% end %}{% block body %}{% end %}"
CHILD = (
    "{% extends 'shell.html' %}\n"
    "{% block title %}App{% end %}\n"
    "{% block title_oob %}oob title{% end %}\n"
    "{% block body %}hi{% end %}\n"
    "{% block typo_block %}oops{% end %}\n"
)
OOB_CHILD = (
    "{% extends 'shell.html' %}\n"
    "{% block title %}App{% end %}\n"
    "{% block title_oob %}oob title{% end %}\n"
    "{% block sidebar_oob %}side{% end %}\n"
    "{% block body %}hi{% end %}\n"
)
NOQA_CHILD = (
    "{% extends 'shell.html' %}\n"
    "{% block title %}App{% end %}\n"
    "{# kida: noqa: K-WARN-003 #}\n"
    "{% block title_oob %}oob title{% end %}\n"
    "{% block sidebar_oob %}side{% end %} {# kida: noqa: K-WARN-003 #}\n"
    "{% block body %}hi{% end %}\n"
    "{% block typo_block %}oops{% end %}\n"
)


def _loader_map() -> dict[str, str]:
    return {"shell.html": PARENT, "layout.html": CHILD}


def _compile_findings(env: Environment, name: str) -> list[tuple[str, int | None, str]]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        template = env.get_template(name)
    return [
        (warning.code.value, warning.lineno, warning.message)
        for warning in template.warnings
        if warning.code is ErrorCode.BLOCK_NOT_IN_PARENT
    ]


def _source_check_findings(
    env: Environment, name: str, source: str
) -> list[tuple[str, int | None, str]]:
    report = diagnose_source(source, name=name, environment=env)
    return [
        (item.code, item.span.start.line if item.span.start else None, item.message)
        for item in report.diagnostics
        if item.code == "K-WARN-003"
    ]


def _directory_check_findings(root: Path) -> list[tuple[str, str | None, int | None, str]]:
    report = diagnose_directory(root)
    return [
        (
            item.code,
            item.span.path,
            item.span.start.line if item.span.start else None,
            item.message,
        )
        for item in report.diagnostics
        if item.code == "K-WARN-003"
    ]


def _write_fixture(root: Path, child: str) -> None:
    (root / "shell.html").write_text(PARENT, encoding="utf-8")
    (root / "layout.html").write_text(child, encoding="utf-8")


def test_compile_and_check_report_the_same_dead_overrides(tmp_path: Path) -> None:
    _write_fixture(tmp_path, CHILD)
    env = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=False)
    compiled = _compile_findings(env, "layout.html")
    source_checked = _source_check_findings(env, "layout.html", CHILD)
    directory_checked = [
        (code, lineno, message)
        for code, _path, lineno, message in _directory_check_findings(tmp_path)
    ]

    assert compiled
    assert compiled == source_checked == directory_checked
    names = {message.split("'")[1] for _code, _line, message in compiled}
    assert names == {"title_oob", "typo_block"}
    assert all("render_block()" in message for _code, _line, message in compiled)
    assert all("register_rendered_block" in message for _code, _line, message in compiled)


def test_kida_check_matches_compile_findings(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_fixture(tmp_path, CHILD)
    env = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=False)
    compiled = _compile_findings(env, "layout.html")
    assert main(["check", str(tmp_path), "--format", "json"]) == 1
    payload = capsys.readouterr().out
    for _code, lineno, message in compiled:
        assert "K-WARN-003" in payload
        assert message in payload
        assert f'"line": {lineno}' in payload


def test_registered_rendered_blocks_suppress_in_compile_and_check(tmp_path: Path) -> None:
    _write_fixture(tmp_path, OOB_CHILD)
    env = Environment(
        loader=FileSystemLoader(str(tmp_path)),
        bytecode_cache=False,
        rendered_blocks={"title_oob", "sidebar_oob"},
    )
    compiled = _compile_findings(env, "layout.html")
    source_checked = _source_check_findings(env, "layout.html", OOB_CHILD)
    assert compiled == []
    assert source_checked == []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        template = env.get_template("layout.html")
    assert template.render_block("title_oob") == "oob title"


def test_register_rendered_block_suppresses_later_compiles(tmp_path: Path) -> None:
    _write_fixture(tmp_path, OOB_CHILD)
    env = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=False)
    env.register_rendered_block("title_oob")
    env.register_rendered_block("sidebar_oob")
    assert _compile_findings(env, "layout.html") == []
    assert _source_check_findings(env, "layout.html", OOB_CHILD) == []


def test_noqa_suppresses_in_compile_and_check(tmp_path: Path) -> None:
    _write_fixture(tmp_path, NOQA_CHILD)
    env = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=False)
    compiled = _compile_findings(env, "layout.html")
    source_checked = _source_check_findings(env, "layout.html", NOQA_CHILD)
    directory_checked = [
        (code, lineno, message)
        for code, _path, lineno, message in _directory_check_findings(tmp_path)
    ]
    assert compiled == source_checked == directory_checked
    assert len(compiled) == 1
    assert compiled[0][1] == 7
    assert "typo_block" in compiled[0][2]


def test_strict_warnings_allows_registered_blocks() -> None:
    env = Environment(
        loader=DictLoader({"shell.html": PARENT, "layout.html": OOB_CHILD}),
        rendered_blocks={"title_oob", "sidebar_oob"},
        strict_warnings=True,
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        template = env.get_template("layout.html")
    assert template.render_block("sidebar_oob") == "side"


def test_strict_warnings_still_raises_for_genuine_dead_overrides() -> None:
    env = Environment(
        loader=DictLoader(_loader_map()),
        strict_warnings=True,
    )
    with pytest.raises(TemplateSyntaxError) as exc:
        env.get_template("layout.html")
    assert exc.value.code is ErrorCode.BLOCK_NOT_IN_PARENT


def test_genuine_dead_override_still_warns() -> None:
    env = Environment(loader=DictLoader(_loader_map()))
    found = _compile_findings(env, "layout.html")
    assert any("typo_block" in message for _code, _line, message in found)
    assert any("does not override anything" in message for _code, _line, message in found)


def test_kida_check_strict_warnings_promotes_genuine_dead_override(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write_fixture(tmp_path, CHILD)
    assert main(["check", str(tmp_path), "--strict-warnings", "--format", "json"]) == 1
    payload = capsys.readouterr().out
    assert '"severity": "error"' in payload
    assert "K-WARN-003" in payload


def test_diagnose_directory_strict_warnings_matches_compile(tmp_path: Path) -> None:
    _write_fixture(tmp_path, CHILD)
    env = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=False)
    compiled = _compile_findings(env, "layout.html")
    report = diagnose_directory(tmp_path, options=DiagnosticOptions(strict_warnings=True))
    checked = [
        (item.code, item.span.start.line if item.span.start else None, item.message)
        for item in report.diagnostics
        if item.code == "K-WARN-003"
    ]
    assert compiled == checked
    assert all(
        item.severity.value == "error" for item in report.diagnostics if item.code == "K-WARN-003"
    )


def test_concurrent_register_rendered_block_keeps_every_name() -> None:
    env = Environment()
    names = [f"oob_{index}" for index in range(16)]
    barrier = threading.Barrier(len(names))

    def register(name: str) -> None:
        barrier.wait()
        env.register_rendered_block(name)

    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        list(pool.map(register, names))
    assert env.rendered_blocks == frozenset(names)
