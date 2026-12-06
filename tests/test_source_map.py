"""Offline checks for source-map provenance and navigation."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "source_map.py"
RENDER = "src/kida/compiler/compile.py"


def _load():
    spec = importlib.util.spec_from_file_location("kida_source_map", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


source_map = _load()


def commit(root: Path) -> None:
    source_map.git(root, "add", ".")
    source_map.git(
        root,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "core.hooksPath=/dev/null",
        "commit",
        "-qm",
        "fixture",
    )


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    source_map.git(root, "init", "-q")
    compile_file = root / RENDER
    compile_file.parent.mkdir(parents=True)
    compile_file.write_text("def compile_template(): ...\n", encoding="utf-8")
    (compile_file.parent / "README.md").write_text("non-code file\n", encoding="utf-8")
    commit(root)
    return root


def write_index(root: Path) -> None:
    index = root / source_map.INDEX
    index.parent.mkdir()
    index.write_text(
        json.dumps(
            {
                "schema": source_map.INDEX_SCHEMA,
                "revision": source_map.head(root),
                "graphify": source_map.GRAPHIFY_VERSION,
                "nodes": {
                    "compile": ["compile_template()", "compiler/compile.py", "L12"],
                    "render": ["render()", "template/core.py", "L40"],
                    "escape": ["escape()", "utils/html.py", "L88"],
                },
                "edges": [
                    ["render", "compile", "calls", "INFERRED", "template/core.py", "L55"],
                    ["render", "escape", "calls", "INFERRED", "template/core.py", "L70"],
                ],
            }
        ),
        encoding="utf-8",
    )


def test_snapshot_uses_committed_source_only(repo: Path, tmp_path: Path) -> None:
    compile_file = repo / RENDER
    compile_file.write_text("uncommitted edit\n", encoding="utf-8")
    (compile_file.parent / "untracked.py").touch()
    output = tmp_path / "archive"
    paths = source_map.snapshot(repo, source_map.head(repo), output)
    assert paths == {"compiler/compile.py"}
    assert (output / RENDER).read_text(encoding="utf-8") == "def compile_template(): ...\n"


def test_symbol_neighbors_show_real_direction_and_sibling_call(repo: Path) -> None:
    write_index(repo)
    result = "\n".join(source_map.neighbors(repo, RENDER, "compile_template"))
    assert "Anchor compile_template() at src/kida/compiler/compile.py:12" in result
    assert (
        "render() (src/kida/template/core.py:40) "
        "--calls [INFERRED]--> compile_template() (src/kida/compiler/compile.py:12) "
        "at src/kida/template/core.py:55"
    ) in result
    assert "Other calls from callers" in result
    assert "escape() (src/kida/utils/html.py:88)" in result


def test_rejects_stale_index(repo: Path) -> None:
    write_index(repo)
    (repo / RENDER).write_text("# new revision\n", encoding="utf-8")
    commit(repo)
    with pytest.raises(ValueError, match="stale for HEAD"):
        source_map.neighbors(repo, RENDER, None)


@pytest.mark.parametrize(
    "path",
    ["/src/kida/foo.py", "src/kida/../foo.py", "docs/foo.py"],
)
def test_rejects_paths_outside_source(repo: Path, path: str) -> None:
    with pytest.raises(ValueError, match="repository-relative"):
        source_map.neighbors(repo, path, None)


def test_reports_missing_index_and_anchor(repo: Path) -> None:
    with pytest.raises(ValueError, match="No source map"):
        source_map.neighbors(repo, RENDER, None)
    write_index(repo)
    with pytest.raises(ValueError, match="No indexed anchor"):
        source_map.neighbors(repo, RENDER, "nonexistent")


def test_build_requests_standard_python_and_explains_bootstrap_failure(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real_run = subprocess.run

    def fail_uv(command, **kwargs):
        if command[0] != "/test/uv":
            return real_run(command, **kwargs)
        assert command[command.index("--python") + 1] == "cpython@3.13"
        assert "VIRTUAL_ENV" not in kwargs["env"]
        assert "OPENAI_API_KEY" not in kwargs["env"]
        assert "UV_PYTHON_DOWNLOADS" not in kwargs["env"]
        raise subprocess.CalledProcessError(2, command)

    monkeypatch.setattr(source_map.shutil, "which", lambda _: "/test/uv")
    monkeypatch.setattr(source_map.subprocess, "run", fail_uv)
    monkeypatch.setenv("VIRTUAL_ENV", "/test/active-kida-env")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic-test-value")
    monkeypatch.delenv("UV_PYTHON_DOWNLOADS", raising=False)
    with pytest.raises(ValueError, match=r"uv python install 3\.13"):
        source_map.build(repo)
    assert not (repo / source_map.INDEX).exists()
