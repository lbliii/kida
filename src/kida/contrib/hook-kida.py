"""PyInstaller hook: collect Kida's data files and distribution metadata.

Uses only the standard library, so Kida keeps ``dependencies = []``.
PyInstaller reads the module-level ``datas`` list of (source, destination).
"""

from __future__ import annotations

from importlib.metadata import distributions
from pathlib import Path

import kida

_PACKAGE_ROOT = Path(kida.__file__).resolve().parent
_CODE_SUFFIXES = frozenset({".py", ".pyc", ".pyi"})


def _data_files() -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for path in sorted(_PACKAGE_ROOT.rglob("*")):
        if "__pycache__" in path.parts or path.suffix in _CODE_SUFFIXES or not path.is_file():
            continue
        found.append((str(path), path.parent.relative_to(_PACKAGE_ROOT.parent).as_posix()))
    return found


def _metadata_files() -> list[tuple[str, str]]:
    # Several records can match (for example a stale egg-info next to the
    # source tree); use the first installed one that lists a .dist-info.
    for dist in distributions(name="kida-templates"):
        found: list[tuple[str, str]] = []
        for entry in dist.files or ():
            if not entry.parts or not entry.parts[0].endswith(".dist-info"):
                continue
            located = Path(str(dist.locate_file(entry)))
            if located.is_file():
                found.append((str(located), entry.parent.as_posix()))
        if found:
            return found
    return []


datas = _data_files() + _metadata_files()
