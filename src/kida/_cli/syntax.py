"""``kida syntax --json`` and ``kida syntax --prompt``."""

from __future__ import annotations

from typing import TYPE_CHECKING

from kida._cli.common import write_stdout

if TYPE_CHECKING:
    import argparse


def run(args: argparse.Namespace) -> int:
    """Print the syntax manifest. One of ``--json`` or ``--prompt`` is required."""
    from kida.dialect_manifest import render_prompt, render_syntax_json

    text = render_prompt() if args.prompt else render_syntax_json()
    write_stdout(text, end="")
    return 0
