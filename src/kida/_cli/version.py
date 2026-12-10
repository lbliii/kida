"""``kida --version`` and ``kida --version --json``."""

from __future__ import annotations

import json
import sys
from typing import TypedDict

from kida._cli.common import write_stderr, write_stdout
from kida._dialect import DIALECT_ID

VERSION_SCHEMA = "kida.version/1"


class VersionInfo(TypedDict):
    schema: str
    kida: str
    python: str
    free_threaded: bool
    dialect_id: str


def free_threaded() -> bool:
    """True on a free-threaded build that currently has the GIL disabled."""
    enabled = getattr(sys, "_is_gil_enabled", None)
    return bool(callable(enabled) and not enabled())


def version_info() -> VersionInfo:
    """Build the stable version document from the running interpreter."""
    from kida import __version__

    return {
        "schema": VERSION_SCHEMA,
        "kida": __version__,
        "python": sys.version.split()[0],
        "free_threaded": free_threaded(),
        "dialect_id": DIALECT_ID,
    }


def render_version(info: VersionInfo, *, as_json: bool) -> str:
    """Render one version document. JSON keys are sorted and have no timestamps."""
    if as_json:
        return json.dumps(info, indent=2, sort_keys=True)
    runtime = "free-threaded" if info["free_threaded"] else "GIL enabled"
    return (
        f"kida {info['kida']} (dialect {info['dialect_id']}, "
        f"Python {info['python']}, {runtime})"
    )


def print_version(rest: list[str]) -> int:
    """Print ``kida --version`` output. ``rest`` is everything after the flag."""
    if rest == ["--json"]:
        as_json = True
    elif rest:
        write_stderr("kida: --version accepts only --json")
        return 2
    else:
        as_json = False
    write_stdout(render_version(version_info(), as_json=as_json))
    return 0
