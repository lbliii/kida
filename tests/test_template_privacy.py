"""The Template privacy ratchet allows today's mutations and rejects new reads."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_template_privacy.py"

REMAINING = {
    ("src/kida/compiler/block_recompile.py", "Template._block_names"),
    ("src/kida/compiler/block_recompile.py", "Template._effective_blocks_cache"),
    ("src/kida/compiler/block_recompile.py", "Template._local_blocks_async_stream"),
    ("src/kida/compiler/block_recompile.py", "Template._local_blocks_stream"),
    ("src/kida/compiler/block_recompile.py", "Template._local_blocks_sync"),
    ("src/kida/compiler/block_recompile.py", "Template._namespace"),
    ("src/kida/environment/core.py", "Template._compile_warnings"),
}


def _load():
    spec = importlib.util.spec_from_file_location("kida_template_privacy", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _run(checkout: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        cwd=checkout,
        capture_output=True,
        check=False,
        text=True,
    )


def _tree(tmp_path: Path) -> Path:
    source = tmp_path / "src" / "kida"
    (source / "template").mkdir(parents=True)
    (source / "template" / "core.py").write_text(
        "class Template:\n"
        "    __slots__ = ('_optimized_ast', '_source', '_filename')\n"
        "    def __init__(self):\n"
        "        self._optimized_ast = None\n"
        "        self._source = None\n"
        "        self._filename = None\n"
        "        self._compile_warnings = []\n",
        encoding="utf-8",
    )
    (source / "template" / "helpers.py").write_text(
        "def read(template):\n    return template._optimized_ast\n",
        encoding="utf-8",
    )
    (source / "lexer.py").write_text(
        "class Lexer:\n"
        "    def __init__(self):\n"
        "        self._source = ''\n"
        "        self._filename = None\n"
        "    def rest(self):\n"
        "        return self._source\n",
        encoding="utf-8",
    )
    (source / "check.py").write_text(
        "def run(template, other):\n"
        "    return template._optimized_ast, template._source, other._optimized_ast\n",
        encoding="utf-8",
    )
    return source


def _baseline(tmp_path: Path, findings: list[dict[str, object]]) -> Path:
    path = tmp_path / "baseline.json"
    path.write_text(
        json.dumps({"schema": 1, "findings": findings}, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def test_production_tree_matches_the_baseline() -> None:
    result = _run(ROOT)
    assert result.returncode == 0, result.stderr
    assert "Checked 12 baselined private Template attribute accesses." in result.stdout

    payload = json.loads((ROOT / "scripts" / "template_privacy_baseline.json").read_text())
    assert {(row["path"], row["symbol"]) for row in payload["findings"]} == REMAINING
    assert all(row["symbol"] != "Template._optimized_ast" for row in payload["findings"])


def test_every_template_slot_is_tracked() -> None:
    from kida.template.core import Template

    private, distinctive = _load().classify(ROOT / "src" / "kida")
    slots = {
        name
        for name in Template.__slots__
        if name.startswith("_") and not (name.startswith("__") and name.endswith("__"))
    }
    assert slots <= private
    assert "_compile_warnings" in private
    assert "_optimized_ast" in distinctive
    assert "_source" not in distinctive


def test_same_package_private_read_is_allowed(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(template):\n    return template.filename\n"
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 0, result.stderr
    assert "Checked 0 baselined" in result.stdout


def test_new_cross_package_private_read_fails(tmp_path: Path) -> None:
    _tree(tmp_path)
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 1
    assert (
        "src/kida/check.py:2: new private Template attribute 'Template._optimized_ast' "
        "(2, baseline allows 0)."
    ) in result.stderr
    assert (
        "src/kida/check.py:2: new private Template attribute 'Template._source' "
        "(1, baseline allows 0)."
    ) in result.stderr
    assert "scripts/template_privacy_baseline.json" in result.stderr


def test_public_property_is_not_a_private_read(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(template):\n"
        "    return template.optimized_ast, template.source, template.filename\n",
        encoding="utf-8",
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 0, result.stderr


def test_ambiguous_self_read_is_allowed(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text("VALUE = 1\n", encoding="utf-8")
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 0, result.stderr


def test_distinctive_name_is_flagged_on_any_receiver(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(value):\n    return value._compile_warnings\n",
        encoding="utf-8",
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 1
    assert "Template._compile_warnings" in result.stderr


def test_literal_getattr_is_flagged(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(template):\n    return getattr(template, '_optimized_ast', None)\n",
        encoding="utf-8",
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 1
    assert "Template._optimized_ast" in result.stderr


def test_dynamic_getattr_on_a_template_is_flagged(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(template, name):\n    return getattr(template, name)\n",
        encoding="utf-8",
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 1
    assert "Template.<dynamic>" in result.stderr


def test_dynamic_getattr_on_another_object_is_allowed(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(node, name):\n    return getattr(node, name)\n",
        encoding="utf-8",
    )
    baseline = _baseline(tmp_path, [])

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 0, result.stderr


def test_removed_private_read_must_leave_the_baseline(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text("VALUE = 1\n", encoding="utf-8")
    baseline = _baseline(
        tmp_path,
        [{"path": "src/kida/check.py", "symbol": "Template._optimized_ast", "count": 1}],
    )

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 1
    assert (
        "src/kida/check.py: baselined private Template attribute 'Template._optimized_ast' is gone "
        "(baseline 1, found 0)."
    ) in result.stderr


def test_write_replaces_the_baseline(tmp_path: Path) -> None:
    _tree(tmp_path)
    (tmp_path / "src" / "kida" / "check.py").write_text(
        "def run(template):\n    return template._optimized_ast\n",
        encoding="utf-8",
    )
    baseline = tmp_path / "baseline.json"

    result = _run(
        tmp_path,
        "--source",
        str(tmp_path / "src" / "kida"),
        "--baseline",
        str(baseline),
        "--write",
    )
    assert result.returncode == 0, result.stderr
    payload = json.loads(baseline.read_text(encoding="utf-8"))
    assert payload == {
        "schema": 1,
        "findings": [
            {
                "path": "src/kida/check.py",
                "symbol": "Template._optimized_ast",
                "count": 1,
            }
        ],
    }


def test_missing_source_is_a_check_error(tmp_path: Path) -> None:
    result = _run(tmp_path)
    assert result.returncode == 2
    assert "src/kida: source directory missing" in result.stderr


def test_bad_baseline_schema_is_a_check_error(tmp_path: Path) -> None:
    _tree(tmp_path)
    baseline = tmp_path / "baseline.json"
    baseline.write_text("{}\n", encoding="utf-8")

    result = _run(tmp_path, "--source", str(tmp_path / "src" / "kida"), "--baseline", str(baseline))
    assert result.returncode == 2
    assert "expected schema 1" in result.stderr
