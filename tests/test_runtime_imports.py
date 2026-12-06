"""Exercise the production runtime-import check through its CLI."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_runtime_imports.py"


def _run(checkout: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=checkout,
        capture_output=True,
        check=False,
        text=True,
    )


def test_production_tree_has_no_undeclared_runtime_imports() -> None:
    result = _run(ROOT)
    assert result.returncode == 0, result.stderr
    assert "Checked " in result.stdout
    assert "runtime import violations" in result.stdout


def test_stdlib_kida_and_guarded_optional_imports_pass(tmp_path: Path) -> None:
    source = tmp_path / "src/kida"
    (source / "contrib").mkdir(parents=True)
    (source / "utils").mkdir()
    (source / "feature.py").write_text(
        """\
import ast
from pathlib import Path
from kida.environment import Environment
from .feature import helper
from kida._cli.bootstrap import main as _main

def load(name):
    import importlib
    importlib.import_module("kida.template")
    importlib.import_module(".core", package="kida.environment")
""",
        encoding="utf-8",
    )
    (source / "contrib" / "adapter.py").write_text(
        """\
def render(app):
    from flask import current_app
    from starlette.responses import HTMLResponse
    import django
    return current_app, HTMLResponse, django
""",
        encoding="utf-8",
    )
    (source / "utils" / "width.py").write_text(
        """\
def configure():
    try:
        from wcwidth import wcwidth as _wcwidth
    except ImportError:
        _wcwidth = None
    return _wcwidth
""",
        encoding="utf-8",
    )
    (source / "_cli").mkdir()
    (source / "_cli" / "bootstrap.py").write_text(
        """\
from importlib import import_module
from types import MappingProxyType

_COMMAND_MODULES = MappingProxyType({"check": "kida._cli.check"})

def main(command):
    return import_module(_COMMAND_MODULES[command])
""",
        encoding="utf-8",
    )
    (tmp_path / "not_production.py").write_text("import requests\n", encoding="utf-8")

    result = _run(tmp_path)
    assert result.returncode == 0, result.stderr
    assert "Checked 4 Python files" in result.stdout


def test_third_party_and_unguarded_optional_imports_fail(tmp_path: Path) -> None:
    source = tmp_path / "src/kida"
    source.mkdir(parents=True)
    (source / "mutant.py").write_text(
        """\
import requests
from pip import __version__
import importlib

def widen():
    from wcwidth import wcwidth

def load():
    importlib.import_module("hypothesis")
    importlib.import_module(name="pytest")
    from flask import Flask
""",
        encoding="utf-8",
    )
    contrib = source / "contrib"
    contrib.mkdir()
    (contrib / "eager.py").write_text(
        """\
import flask

def render():
    from starlette.responses import HTMLResponse
    return flask, HTMLResponse
""",
        encoding="utf-8",
    )

    result = _run(tmp_path)
    assert result.returncode == 1
    assert result.stderr.splitlines() == [
        "src/kida/contrib/eager.py:1: optional framework import 'flask' must stay inside a "
        "function under src/kida/contrib",
        "src/kida/mutant.py:1: third-party import 'requests'. The installed package keeps "
        "dependencies = []. Use the standard library or kida, and keep optional integrations "
        "behind their documented guards.",
        "src/kida/mutant.py:2: third-party import 'pip.__version__'. The installed package keeps "
        "dependencies = []. Use the standard library or kida, and keep optional integrations "
        "behind their documented guards.",
        "src/kida/mutant.py:6: optional accelerator import 'wcwidth.wcwidth' must stay inside a "
        "function and an ImportError handler",
        "src/kida/mutant.py:9: third-party import 'hypothesis'. The installed package keeps "
        "dependencies = []. Use the standard library or kida, and keep optional integrations "
        "behind their documented guards.",
        "src/kida/mutant.py:10: third-party import 'pytest'. The installed package keeps "
        "dependencies = []. Use the standard library or kida, and keep optional integrations "
        "behind their documented guards.",
        "src/kida/mutant.py:11: optional framework import 'flask.Flask' must stay inside a "
        "function under src/kida/contrib",
    ]


def test_unproven_dynamic_import_fails(tmp_path: Path) -> None:
    source = tmp_path / "src/kida"
    source.mkdir(parents=True)
    (source / "loader.py").write_text(
        """\
import importlib

def load(name):
    return importlib.import_module(name)
""",
        encoding="utf-8",
    )

    result = _run(tmp_path)
    assert result.returncode == 1
    assert (
        "src/kida/loader.py:4: dynamic import could not be proven to stay in the "
        "standard library or kida."
    ) in result.stderr


def test_missing_and_empty_source_are_check_errors(tmp_path: Path) -> None:
    missing = _run(tmp_path)
    assert missing.returncode == 2
    assert "src/kida: source directory missing" in missing.stderr

    (tmp_path / "src/kida").mkdir(parents=True)
    empty = _run(tmp_path)
    assert empty.returncode == 2
    assert "src/kida: no Python source files found" in empty.stderr


def test_parse_failure_is_a_check_error(tmp_path: Path) -> None:
    source = tmp_path / "src/kida"
    source.mkdir(parents=True)
    (source / "unparseable.py").write_text("from kida import\n", encoding="utf-8")

    result = _run(tmp_path)
    assert result.returncode == 2
    assert "src/kida/unparseable.py:1: could not parse Python source" in result.stderr
