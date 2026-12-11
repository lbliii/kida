"""Bytecode cache placement for frozen and read-only template directories.

A frozen app (PyInstaller and similar) ships its templates inside the app
bundle. Writing a cache there changes a signed bundle, and the bundle may be
read-only. When Kida is frozen, or when the default cache location next to the
templates cannot be written, the automatic cache moves to a per-user cache
directory. When no per-user directory is available, there is no cache.
"""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

__all__ = ["auto_bytecode_cache_dir", "is_frozen", "user_cache_root"]


def is_frozen() -> bool:
    """Return True when running inside a frozen app bundle."""
    return bool(getattr(sys, "frozen", False))


def user_cache_root() -> Path | None:
    """Return the platform's per-user cache directory, or None if unknown."""
    try:
        home = Path.home()
    except RuntimeError, KeyError:
        home = None
    if sys.platform == "darwin":
        return home / "Library" / "Caches" if home is not None else None
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        if local:
            return Path(local)
        return home / "AppData" / "Local" if home is not None else None
    xdg = os.environ.get("XDG_CACHE_HOME")
    if xdg and Path(xdg).is_absolute():
        return Path(xdg)
    return home / ".cache" if home is not None else None


def _is_writable(path: Path) -> bool:
    """Return True when path, or its nearest existing ancestor, is writable."""
    current = path
    while not current.exists():
        parent = current.parent
        if parent == current:
            return False
        current = parent
    return current.is_dir() and os.access(current, os.W_OK)


def auto_bytecode_cache_dir(template_root: Path) -> Path | None:
    """Choose the automatic bytecode cache directory for a template root.

    Outside a frozen app, the cache stays in ``<root>/__pycache__/kida`` when
    that location is writable. Otherwise it goes to
    ``<user cache>/kida/bytecode/<digest of root>``, so each app and template
    root gets its own directory and nothing is written inside the bundle.
    """
    default = template_root / "__pycache__" / "kida"
    if not is_frozen() and _is_writable(default):
        return default
    root = user_cache_root()
    if root is None:
        return None
    digest = hashlib.sha256(str(template_root).encode("utf-8")).hexdigest()[:16]
    return root / "kida" / "bytecode" / digest
