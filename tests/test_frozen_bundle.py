"""Build a real PyInstaller app and render templates from its read-only bundle.

Skipped unless PyInstaller is importable. CI runs it in the frozen-bundle job
with `uv run --with pyinstaller`. The build uses no Kida-specific PyInstaller
flags: Kida's hook collects its own data and metadata.
"""

from __future__ import annotations

import importlib.util
import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = [
    pytest.mark.skipif(
        importlib.util.find_spec("PyInstaller") is None, reason="PyInstaller not installed"
    ),
    pytest.mark.skipif(sys.platform == "win32", reason="POSIX bundle layout"),
    pytest.mark.skipif(
        hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores read-only bits"
    ),
    pytest.mark.timeout(900),
]

APP = """
import json, sys
from pathlib import Path
import kida
from kida import Environment, FileSystemLoader, PackageLoader
from kida.terminal import terminal_env
base = Path(sys._MEIPASS)
fs = Environment(loader=FileSystemLoader(base / "app_templates"))
pkg = Environment(loader=PackageLoader("frozenpkg", "templates"))
print(json.dumps({
    "frozen": bool(getattr(sys, "frozen", False)),
    "version": kida.__version__,
    "fs": fs.get_template("hello.html").render(name="frozen"),
    "fs_again": fs.get_template("hello.html").render(name="again"),
    "pkg": pkg.get_template("page.html").render(name="pkg"),
    "presets": PackageLoader("kida", "readme/presets").list_templates(),
    "terminal": bool(terminal_env().loader.get_source("components.txt")[0]),
}))
"""


def _tree(root: Path) -> list[str]:
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*"))


def _set_writable(root: Path, writable: bool) -> None:
    paths = [*root.rglob("*"), root] if not writable else [root, *root.rglob("*")]
    for path in paths:
        if path.is_symlink():
            continue
        mode = path.stat().st_mode
        path.chmod(mode | stat.S_IWUSR if writable else mode & ~0o222)


def test_frozen_onedir_app_renders_from_read_only_bundle(tmp_path):
    import kida

    src = tmp_path / "src"
    (src / "app_templates").mkdir(parents=True)
    (src / "app_templates" / "hello.html").write_text("Hello {{ name }}")
    (src / "frozenpkg" / "templates").mkdir(parents=True)
    (src / "frozenpkg" / "__init__.py").write_text("")
    (src / "frozenpkg" / "templates" / "page.html").write_text("Page {{ name }}")
    (src / "main.py").write_text(APP)
    sep = os.pathsep
    subprocess.run(
        [
            sys.executable,
            "-m",
            "PyInstaller",
            "--onedir",
            "--noconfirm",
            "--log-level",
            "WARN",
            "--distpath",
            str(tmp_path / "dist"),
            "--workpath",
            str(tmp_path / "work"),
            "--specpath",
            str(tmp_path / "work"),
            "--paths",
            str(src),
            "--hidden-import",
            "frozenpkg",
            "--add-data",
            f"{src / 'app_templates'}{sep}app_templates",
            "--add-data",
            f"{src / 'frozenpkg' / 'templates'}{sep}frozenpkg/templates",
            str(src / "main.py"),
        ],
        check=True,
        cwd=tmp_path,
    )
    bundle = tmp_path / "dist" / "main"
    before = _tree(bundle)
    home = tmp_path / "home"
    home.mkdir()
    env = {**os.environ, "HOME": str(home), "XDG_CACHE_HOME": str(home / ".cache")}
    _set_writable(bundle, writable=False)
    try:
        result = subprocess.run(
            [str(bundle / "main")], capture_output=True, text=True, check=True, env=env
        )
    finally:
        _set_writable(bundle, writable=True)

    out = json.loads(result.stdout)
    assert out == {
        "frozen": True,
        "version": kida.__version__,
        "fs": "Hello frozen",
        "fs_again": "Hello again",
        "pkg": "Page pkg",
        "presets": ["cli.kida", "default.kida", "library.kida", "minimal.kida"],
        "terminal": True,
    }
    assert _tree(bundle) == before
    assert list(home.rglob("*.pyc"))
