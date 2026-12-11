"""PyInstaller integration for Kida.

Kida registers this directory through the ``pyinstaller40`` ``hook-dirs``
entry point, so apps frozen with PyInstaller collect Kida's built-in templates
and package metadata without extra command-line flags.
"""

from __future__ import annotations

from pathlib import Path

__all__ = ["get_hook_dirs"]


def get_hook_dirs() -> list[str]:
    """Return the directories that hold Kida's PyInstaller hooks."""
    return [str(Path(__file__).resolve().parent)]
