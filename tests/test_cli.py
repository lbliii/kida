"""Tests for ``kida`` CLI."""

import json
import subprocess
import sys
from pathlib import Path


def test_check_passes_on_examples_templates() -> None:
    from kida.cli import main

    root = Path(__file__).resolve().parents[1] / "examples" / "htmx_partials" / "templates"
    assert root.is_dir()
    assert main(["check", str(root)]) == 0


def test_check_reports_bad_template(tmp_path: Path) -> None:
    from kida.cli import main

    (tmp_path / "bad.html").write_text("{% if x %}", encoding="utf-8")
    assert main(["check", str(tmp_path)]) != 0


def test_check_strict_rejects_unified_end(tmp_path: Path) -> None:
    from kida.cli import main

    (tmp_path / "t.html").write_text("{% if x %}y{% end %}", encoding="utf-8")
    assert main(["check", "--strict", str(tmp_path)]) == 1


def test_check_strict_allows_explicit_endif(tmp_path: Path) -> None:
    from kida.cli import main

    (tmp_path / "t.html").write_text("{% if x %}y{% endif %}", encoding="utf-8")
    assert main(["check", "--strict", str(tmp_path)]) == 0


def test_version_text_and_json(capsys) -> None:
    from kida import __version__
    from kida._cli.version import free_threaded
    from kida._dialect import DIALECT_ID
    from kida.cli import main
    from kida.dialect_manifest import dialect_digest

    assert main(["--version"]) == 0
    text = capsys.readouterr().out.strip()
    assert text.startswith(
        f"kida {__version__} (dialect {DIALECT_ID}, Python {sys.version.split()[0]}, "
    )
    assert text.endswith(("free-threaded)", "GIL enabled)"))

    assert main(["-V", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert list(payload) == [
        "dialect_digest",
        "dialect_id",
        "free_threaded",
        "kida",
        "python",
        "schema",
    ]
    assert payload == {
        "dialect_digest": dialect_digest(),
        "dialect_id": DIALECT_ID,
        "free_threaded": free_threaded(),
        "kida": __version__,
        "python": sys.version.split()[0],
        "schema": "kida.version/1",
    }
    assert len(payload["dialect_digest"]) == 64


def test_version_rejects_extra_flags(capsys) -> None:
    from kida.cli import main

    assert main(["--version", "--verbose"]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--json" in captured.err


def test_module_invocation() -> None:
    root = Path(__file__).resolve().parents[1] / "examples" / "htmx_partials" / "templates"
    proc = subprocess.run(
        [sys.executable, "-m", "kida", "check", str(root)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0
