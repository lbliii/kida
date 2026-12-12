"""Ahead-of-time precompile cache: report, readonly load, and determinism."""

from __future__ import annotations

import json
import sys
import sysconfig
from pathlib import Path

import pytest

from kida import DictLoader, Environment, FileSystemLoader
from kida.bytecode_cache import (
    _CACHE_ABI_TAG,
    _PY_VERSION_TAG,
    PRECOMPILE_SCHEMA,
    BytecodeCache,
    PrecompiledCacheError,
    hash_source,
)
from kida.cli import main
from kida.compiler.core import Compiler
from tests.test_bytecode_cache_differential import CASES


def _write_tree(root: Path) -> None:
    files = {
        "base.html": "<html>{% block body %}{% endblock %}</html>",
        "partial.html": "<i>part</i>",
        "components.html": "{% def badge(label) %}<b>{{ label }}</b>{% end %}",
        "notes.txt": "NOTE",
        "page.html": (
            '{% extends "base.html" %}'
            '{% from "components.html" import badge %}'
            '{% block body %}{{ badge(label) }}{% include "./partial.html" %}'
            '{% include "notes.txt" %}{% endblock %}'
        ),
        "sub/child.html": '{% include "./sibling.html" %}',
        "sub/sibling.html": "sib",
        "other.html": "other",
        "bad.html": "{% if %}",
    }
    for name, source in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(source)


def _files(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _env(root: Path, **kwargs: object) -> Environment:
    return Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=False,
        **kwargs,
    )


def test_precompile_reaches_includes_extends_components_and_normalizes_names(
    tmp_path: Path,
) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    report = _env(root).precompile(names=["./page.html", "page.html"], cache=cache_dir)

    assert report.ok
    assert report.schema == PRECOMPILE_SCHEMA
    names = [entry.name for entry in report.templates]
    assert names == sorted(names)
    assert set(names) == {
        "base.html",
        "components.html",
        "notes.txt",
        "page.html",
        "partial.html",
    }
    assert all(not name.startswith("./") for name in names)
    manifest = json.loads((cache_dir / "manifest.json").read_text())
    assert manifest["schema"] == PRECOMPILE_SCHEMA
    assert manifest["abi"] == _CACHE_ABI_TAG
    assert [row["name"] for row in manifest["templates"]] == names
    assert "timestamp" not in json.dumps(manifest)
    assert list(manifest) == ["schema", "abi", "templates"]

    child_dir = tmp_path / "child-cache"
    child = _env(root).precompile(names=["./sub/child.html"], cache=child_dir)
    assert [entry.name for entry in child.templates] == ["sub/child.html", "sub/sibling.html"]

    fresh = _env(root).get_template("page.html").render(label="Hi")
    assert fresh == "<html><b>Hi</b><i>part</i>NOTE</html>"


def test_syntax_error_is_a_row_and_does_not_write_a_partial_file(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    report = _env(root).precompile(cache=cache_dir)

    errors = {entry.name: entry.error for entry in report.templates if entry.error}
    assert set(errors) == {"bad.html"}
    assert errors["bad.html"]
    assert report.ok is False
    written = _files(cache_dir)
    assert "manifest.json" in written
    assert not any(name.endswith(".tmp") for name in written)
    assert not any("bad" in name for name in written)
    manifest = json.loads(written["manifest.json"])
    assert "bad.html" not in {row["name"] for row in manifest["templates"]}
    assert "notes.txt" in {row["name"] for row in manifest["templates"]}
    assert "other.html" in {row["name"] for row in manifest["templates"]}


def test_readonly_cache_never_writes(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "manifest.json").write_text("{}\n")
    before = _files(cache_dir)
    cache = BytecodeCache(cache_dir, readonly=True)
    code = compile("x = 1", "<t>", "exec")

    cache.set("page.html", "abc", code)
    assert cache.clear() == 0
    assert cache.cleanup() == 0

    assert _files(cache_dir) == before


def test_readonly_first_render_does_not_compile_hash_or_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    before_templates = _files(root)
    before_cache = _files(cache_dir)
    compile_calls = {"n": 0}
    original = Compiler.compile

    def counting(self: Compiler, *args: object, **kwargs: object) -> object:
        compile_calls["n"] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Compiler, "compile", counting)

    def fail_hash(source: str) -> str:
        raise AssertionError(f"hashed source {source!r}")

    monkeypatch.setattr("kida.bytecode_cache.hash_source", fail_hash)
    cache = BytecodeCache(cache_dir, readonly=True)
    runtime = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=cache,
    )

    assert runtime.get_template("page.html").render(label="Hi") == (
        "<html><b>Hi</b><i>part</i>NOTE</html>"
    )
    assert compile_calls["n"] == 0
    assert _files(root) == before_templates
    assert _files(cache_dir) == before_cache


def test_sealed_render_keeps_precompiled_output_when_source_changes(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    (root / "page.html").write_text("<p>changed</p>")
    runtime = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=BytecodeCache(cache_dir, readonly=True),
    )

    assert runtime.get_template("page.html").render(label="Hi") == (
        "<html><b>Hi</b><i>part</i>NOTE</html>"
    )


def test_auto_reload_hashes_changed_source_and_does_not_write(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    before = _files(cache_dir)
    (root / "page.html").write_text("<p>changed</p>")
    runtime = Environment(
        loader=FileSystemLoader(root),
        auto_reload=True,
        bytecode_cache=BytecodeCache(cache_dir, readonly=True),
    )

    assert runtime.get_template("page.html").render(label="Hi") == "<p>changed</p>"
    assert _files(cache_dir) == before


def test_abi_mismatch_and_missing_entry_raise(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    manifest_path = cache_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["abi"] = "py314_kida0_0_0_ast2_warn1"
    manifest_path.write_text(json.dumps(manifest))
    mismatched = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=BytecodeCache(cache_dir, readonly=True),
    )
    with pytest.raises(PrecompiledCacheError, match="ABI mismatch"):
        mismatched.get_template("page.html")

    manifest["abi"] = _CACHE_ABI_TAG
    manifest["templates"] = [row for row in manifest["templates"] if row["name"] != "page.html"]
    manifest_path.write_text(json.dumps(manifest))
    missing = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=BytecodeCache(cache_dir, readonly=True),
    )
    with pytest.raises(PrecompiledCacheError, match="not in the precompiled cache manifest"):
        missing.get_template("page.html")
    assert missing.get_template("base.html").render() == "<html></html>"


def test_on_mismatch_recompile_compiles_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    for path in cache_dir.glob("*.pyc"):
        path.unlink()
    manifest_path = cache_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["abi"] = "py999_not_this_build"
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    before = _files(cache_dir)
    compile_calls = {"n": 0}
    original = Compiler.compile

    def counting(self: Compiler, *args: object, **kwargs: object) -> object:
        compile_calls["n"] += 1
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Compiler, "compile", counting)
    runtime = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=BytecodeCache(cache_dir, readonly=True, on_mismatch="recompile"),
    )
    assert runtime.get_template("page.html").render(label="Hi") == (
        "<html><b>Hi</b><i>part</i>NOTE</html>"
    )

    assert compile_calls["n"] >= 1
    assert _files(cache_dir) == before


def test_writable_cache_ignores_manifest_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache_dir = tmp_path / "cache"
    _env(root).precompile(names=["page.html"], cache=cache_dir)
    manifest_path = cache_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["abi"] = "not-the-runtime-abi"
    manifest_path.write_text(json.dumps(manifest))
    runtime = Environment(
        loader=FileSystemLoader(root),
        auto_reload=False,
        bytecode_cache=BytecodeCache(cache_dir, on_mismatch="error"),
    )

    assert runtime.get_template("page.html").render(label="Hi") == (
        "<html><b>Hi</b><i>part</i>NOTE</html>"
    )


def test_precompile_output_is_byte_identical(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    first = tmp_path / "one"
    second = tmp_path / "two"
    env = _env(root)
    assert env.precompile(cache=first).to_dict() == env.precompile(cache=second).to_dict()
    assert _files(first) == _files(second)
    assert _files(first)


def test_precompiled_render_matches_fresh_compile(tmp_path: Path) -> None:
    for case in CASES:
        loader = DictLoader(dict(case.files))
        shared = {
            "loader": loader,
            "auto_reload": False,
            "preserve_ast": case.preserve_ast,
            "static_context": case.static_context,
        }
        oracle = Environment(bytecode_cache=False, **shared)
        cache_dir = tmp_path / case.name
        prepared = Environment(bytecode_cache=False, **shared)
        prepared.precompile(cache=cache_dir)
        compiled = Environment(
            bytecode_cache=BytecodeCache(cache_dir, readonly=True),
            **shared,
        )
        assert _outcome(compiled, case.target, case.context) == _outcome(
            oracle, case.target, case.context
        ), case.name


def _outcome(env: Environment, name: str, context: dict[str, object]) -> tuple[str, str]:
    try:
        return ("ok", env.get_template(name).render(**context))
    except Exception as exc:
        return (type(exc).__name__, str(exc))


def test_cli_compile_prints_json_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    out = tmp_path / "out"
    other = tmp_path / "other-root"
    other.mkdir()
    (other / "extra.html").write_text("extra")

    status = main(["compile", str(root), str(other), "--out", str(out)])
    captured = capsys.readouterr()
    report = json.loads(captured.out)

    assert status == 1
    assert captured.err == ""
    assert report["schema"] == PRECOMPILE_SCHEMA
    assert report["abi"] == _CACHE_ABI_TAG
    rows = {row["name"]: row for row in report["templates"]}
    assert "error" in rows["bad.html"]
    assert "source_hash" not in rows["bad.html"]
    assert rows["extra.html"]["source_hash"] == hash_source("extra")
    assert (out / "manifest.json").is_file()

    clean = tmp_path / "clean"
    clean.mkdir()
    (clean / "only.html").write_text("ok")
    clean_out = tmp_path / "clean-out"
    assert main(["compile", str(clean), "--out", str(clean_out)]) == 0
    assert main(["compile", str(tmp_path / "missing"), "--out", str(tmp_path / "nope")]) == 2


def test_abi_tag_includes_free_threaded_marker() -> None:
    version = f"py{sys.version_info.major}{sys.version_info.minor}"
    marker = "t" if sysconfig.get_config_var("Py_GIL_DISABLED") else ""
    assert f"{version}{marker}" == _PY_VERSION_TAG
    assert _CACHE_ABI_TAG.startswith(f"{_PY_VERSION_TAG}_kida")


def test_on_mismatch_rejects_unknown_values(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="on_mismatch"):
        BytecodeCache(tmp_path, on_mismatch="ignore")


def test_precompile_rejects_a_readonly_cache(tmp_path: Path) -> None:
    root = tmp_path / "templates"
    _write_tree(root)
    cache = BytecodeCache(tmp_path / "cache", readonly=True)
    with pytest.raises(ValueError, match="writable"):
        _env(root).precompile(cache=cache)
