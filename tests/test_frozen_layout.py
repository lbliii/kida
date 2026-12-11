"""Frozen-app and read-only layouts: cache placement, version tag, loader errors, hook."""

from __future__ import annotations

import importlib.metadata
import os
import runpy
import stat
import subprocess
import sys
from pathlib import Path

import pytest

import kida
from kida import Environment, FileSystemLoader, PackageLoader, TemplateNotFoundError, bytecode_cache
from kida import __about__ as kida_version
from kida.bytecode_cache import BytecodeCache
from kida.contrib.pyinstaller import get_hook_dirs
from kida.environment import frozen

needs_posix_permissions = pytest.mark.skipif(
    sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
    reason="needs POSIX permissions enforced for a non-root user",
)


def _snapshot(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))


def _make_read_only(root: Path) -> None:
    for path in [*root.rglob("*"), root]:
        mode = path.stat().st_mode
        path.chmod(mode & ~(stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH))


def _make_writable(root: Path) -> None:
    for path in [root, *root.rglob("*")]:
        path.chmod(path.stat().st_mode | stat.S_IWUSR)


@pytest.fixture
def user_cache(tmp_path, monkeypatch):
    cache_root = tmp_path / "user-cache"
    monkeypatch.setattr(frozen, "user_cache_root", lambda: cache_root)
    return cache_root


@pytest.fixture
def read_only_templates(tmp_path):
    root = tmp_path / "bundle" / "templates"
    root.mkdir(parents=True)
    (root / "hello.html").write_text("Hello {{ name }}")
    _make_read_only(root.parent)
    yield root
    _make_writable(root.parent)


@needs_posix_permissions
def test_cache_in_read_only_directory_does_not_raise(read_only_templates):
    cache = BytecodeCache(read_only_templates / "__pycache__" / "kida")
    code = compile("x = 1", "<t>", "exec")

    cache.set("hello.html", "abc", code)

    assert cache.get("hello.html", "abc") == (None, None, None)


@needs_posix_permissions
def test_read_only_templates_render_without_writing(read_only_templates, user_cache):
    before = _snapshot(read_only_templates.parent)

    env = Environment(loader=FileSystemLoader(read_only_templates))

    assert env.get_template("hello.html").render(name="frozen") == "Hello frozen"
    assert _snapshot(read_only_templates.parent) == before
    assert list(user_cache.rglob("*.pyc"))


@needs_posix_permissions
def test_read_only_templates_without_user_cache_have_no_cache(read_only_templates, monkeypatch):
    monkeypatch.setattr(frozen, "user_cache_root", lambda: None)

    env = Environment(loader=FileSystemLoader(read_only_templates))

    assert env.get_template("hello.html").render(name="x") == "Hello x"
    assert env._bytecode_cache is None


def test_frozen_app_never_caches_beside_templates(tmp_path, user_cache, monkeypatch):
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "page.html").write_text("Page")
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    env = Environment(loader=FileSystemLoader(templates))

    assert env.get_template("page.html").render() == "Page"
    assert not (templates / "__pycache__").exists()
    assert list(user_cache.rglob("*.pyc"))


def test_unfrozen_writable_templates_keep_pycache_location(tmp_path):
    templates = tmp_path / "templates"
    templates.mkdir()

    assert frozen.auto_bytecode_cache_dir(templates) == templates / "__pycache__" / "kida"


def test_each_template_root_gets_its_own_user_cache(tmp_path, user_cache, monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    first = frozen.auto_bytecode_cache_dir(tmp_path / "a")
    second = frozen.auto_bytecode_cache_dir(tmp_path / "b")

    assert first != second
    assert first is not None and first.is_relative_to(user_cache)


def test_user_cache_root_follows_platform(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert frozen.user_cache_root() == tmp_path
    monkeypatch.setattr(sys, "platform", "darwin")
    assert frozen.user_cache_root() == Path.home() / "Library" / "Caches"


def test_version_does_not_depend_on_package_metadata():
    assert kida.__version__ == kida_version.__version__
    assert kida_version.__version__.replace(".", "_") in bytecode_cache._CACHE_ABI_TAG


def test_cache_tag_matches_when_metadata_is_missing():
    script = (
        "import importlib.metadata as m\n"
        "def missing(*a, **k):\n"
        "    raise m.PackageNotFoundError('kida-templates')\n"
        "m.version = missing\n"
        "m.distribution = missing\n"
        "import kida, kida.bytecode_cache as b\n"
        "print(kida.__version__, b._CACHE_ABI_TAG)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", script], capture_output=True, text=True, check=True
    )

    assert result.stdout.split() == [kida.__version__, bytecode_cache._CACHE_ABI_TAG]


@pytest.fixture
def package_without_templates(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg_no_templates"
    pkg.mkdir()
    (pkg / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    yield "pkg_no_templates"
    sys.modules.pop("pkg_no_templates", None)


def test_missing_package_templates_explain_frozen_layout(package_without_templates):
    loader = PackageLoader(package_without_templates, "templates")

    with pytest.raises(TemplateNotFoundError, match="frozen app"):
        loader.get_source("page.html")
    with pytest.raises(TemplateNotFoundError, match="frozen app"):
        loader.list_templates()


def test_missing_template_in_present_directory_has_no_frozen_hint(tmp_path, monkeypatch):
    pkg = tmp_path / "pkg_with_templates"
    (pkg / "templates").mkdir(parents=True)
    (pkg / "__init__.py").write_text("")
    monkeypatch.syspath_prepend(str(tmp_path))
    try:
        loader = PackageLoader("pkg_with_templates", "templates")
        with pytest.raises(TemplateNotFoundError) as info:
            loader.get_source("absent.html")
        assert "frozen" not in str(info.value)
        assert loader.list_templates() == []
    finally:
        sys.modules.pop("pkg_with_templates", None)


def test_pyinstaller_hook_is_registered():
    entry_points = importlib.metadata.entry_points(group="pyinstaller40")

    assert any(ep.value == "kida.contrib.pyinstaller:get_hook_dirs" for ep in entry_points)
    assert all((Path(d) / "hook-kida.py").is_file() for d in get_hook_dirs())


def test_pyinstaller_hook_collects_templates_and_metadata():
    hook = Path(get_hook_dirs()[0]) / "hook-kida.py"

    datas = runpy.run_path(str(hook))["datas"]
    by_name = {(Path(src).name, dest) for src, dest in datas}

    assert ("default.kida", "kida/readme/presets") in by_name
    assert ("components.txt", "kida/terminal") in by_name
    assert any(dest.endswith(".dist-info") and name == "METADATA" for name, dest in by_name)
    assert not any(src.endswith((".py", ".pyc")) for src, _ in datas)
