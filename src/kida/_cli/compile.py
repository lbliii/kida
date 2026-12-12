"""Implementation of ``kida compile``."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

from kida._cli.common import write_stderr, write_stdout

if TYPE_CHECKING:
    import argparse


def run(args: argparse.Namespace) -> int:
    """Compile every reachable template under the given roots.

    Prints a ``kida.precompile/1`` JSON report on stdout. A per-template
    error is a row in that report and exit code 1. Usage problems exit 2.
    ``--omit-sources`` is not implemented; template sources stay where they
    are so error excerpts still work.
    """
    from kida import Environment, FileSystemLoader

    roots = tuple(path.resolve() for path in args.roots)
    for root in roots:
        if not root.is_dir():
            write_stderr(f"kida compile: not a directory: {root}")
            return 2
    env = Environment(
        loader=FileSystemLoader(list(roots)),
        auto_reload=False,
        bytecode_cache=False,
    )
    report = env.precompile(cache=args.out)
    write_stdout(json.dumps(report.to_dict(), indent=2))
    return 0 if report.ok else 1
