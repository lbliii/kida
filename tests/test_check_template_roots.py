"""kida check can resolve parents from extra template roots."""

from __future__ import annotations

import sys
from pathlib import Path

from kida.cli import main

PARENT = "{% block title %}{% end %}{% block body %}{% end %}"
CHILD = (
    "{% extends 'shell.html' %}\n"
    "{% block title %}App{% end %}\n"
    "{% block title_oob %}oob title{% end %}\n"
    "{% block body %}hi{% end %}\n"
)


def _write_app(root: Path) -> Path:
    pages = root / "pages"
    pages.mkdir()
    (pages / "layout.html").write_text(CHILD, encoding="utf-8")
    return pages


def test_check_without_framework_root_misses_unresolved_parent(tmp_path: Path, capsys) -> None:
    pages = _write_app(tmp_path)
    assert main(["check", str(pages), "--strict-warnings"]) == 0
    assert "K-WARN-003" not in capsys.readouterr().err


def test_check_with_extra_filesystem_root_reports_dead_oob_block(tmp_path: Path, capsys) -> None:
    pages = _write_app(tmp_path)
    framework = tmp_path / "framework"
    framework.mkdir()
    (framework / "shell.html").write_text(PARENT, encoding="utf-8")
    assert (
        main(
            [
                "check",
                str(pages),
                "--template-root",
                str(framework),
                "--strict-warnings",
                "--format",
                "json",
            ]
        )
        == 1
    )
    payload = capsys.readouterr().out
    assert "K-WARN-003" in payload
    assert "title_oob" in payload


def test_rendered_block_flag_suppresses_registered_oob_name(tmp_path: Path, capsys) -> None:
    pages = _write_app(tmp_path)
    framework = tmp_path / "framework"
    framework.mkdir()
    (framework / "shell.html").write_text(PARENT, encoding="utf-8")
    assert (
        main(
            [
                "check",
                str(pages),
                "--template-root",
                str(framework),
                "--rendered-block",
                "title_oob",
                "--strict-warnings",
            ]
        )
        == 0
    )
    assert "K-WARN-003" not in capsys.readouterr().err


def test_package_template_root_resolves_framework_parent(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    pages = _write_app(tmp_path)
    package = tmp_path / "kida_check_fw"
    templates = package / "templates"
    templates.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (templates / "shell.html").write_text(PARENT, encoding="utf-8")
    monkeypatch.syspath_prepend(str(tmp_path))
    sys.modules.pop("kida_check_fw", None)
    assert (
        main(
            [
                "check",
                str(pages),
                "--template-root",
                "kida_check_fw:templates",
                "--strict-warnings",
                "--format",
                "json",
            ]
        )
        == 1
    )
    payload = capsys.readouterr().out
    assert "K-WARN-003" in payload
    assert "title_oob" in payload
