"""Argument parsing for the public ``kida`` command.

``ArgumentParser.add_subparsers`` returns CPython's private subparser action.
This module never names or subclasses that type. It calls the public
``add_parser`` method and configures each command on the
``ArgumentParser`` that method returns.
"""

from __future__ import annotations

import argparse
from pathlib import Path


def _add_check(parser: argparse.ArgumentParser) -> None:
    locations = parser.add_mutually_exclusive_group(required=True)
    locations.add_argument(
        "template_dir",
        nargs="?",
        type=Path,
        help="Root directory passed to FileSystemLoader",
    )
    locations.add_argument(
        "--root",
        action="append",
        default=[],
        dest="template_roots",
        type=str,
        metavar="NAMESPACE=PATH",
        help="Explicit namespaced template root; repeat for multi-root inspection",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help=(
            "Fail if bare 'end' closers are used instead of explicit endif / endcall / endblock / …"
        ),
    )
    parser.add_argument(
        "--validate-calls",
        action="store_true",
        help="Validate macro call sites against def signatures in each template",
    )
    parser.add_argument(
        "--a11y",
        action="store_true",
        help="Check templates for accessibility issues (missing alt, heading order, etc.)",
    )
    parser.add_argument(
        "--typed",
        action="store_true",
        help="Type-check templates against {%% template %%} declarations",
    )
    parser.add_argument(
        "--lint-fragile-paths",
        action="store_true",
        help=(
            "Suggest ./ relative paths for same-folder includes / extends / embeds / imports "
            "so folder moves stay zero-edit"
        ),
    )
    parser.add_argument(
        "--strict-warnings",
        action="store_true",
        help="Treat K-WARN-* template warnings as errors",
    )
    parser.add_argument(
        "--template-root",
        action="append",
        default=[],
        dest="extra_template_roots",
        metavar="PATH|PACKAGE:PATH",
        help=(
            "Extra template search root for parent/include resolution; repeat as needed. "
            "Use PATH for a directory or PACKAGE:PATH for an installed package"
        ),
    )
    parser.add_argument(
        "--rendered-block",
        action="append",
        default=[],
        dest="rendered_blocks",
        metavar="NAME",
        help="Block name rendered by render_block(); repeat to register several names",
    )
    parser.add_argument(
        "--format",
        choices=["text", "json", "sarif"],
        default="text",
        dest="output_format",
        help="Diagnostic output format (default: text)",
    )


def _add_render(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("template", type=Path, help="Path to the template file to render")
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        metavar="FILE",
        help="JSON file providing template context variables",
    )
    parser.add_argument(
        "--data-str",
        type=str,
        default=None,
        metavar="JSON",
        help="Inline JSON string providing template context variables",
    )
    parser.add_argument(
        "--mode",
        choices=["html", "terminal", "markdown"],
        default="html",
        help="Rendering mode (default: html)",
    )
    parser.add_argument(
        "--width",
        type=int,
        default=None,
        help="Override terminal width (terminal mode only)",
    )
    parser.add_argument(
        "--color",
        choices=["none", "basic", "256", "truecolor"],
        default=None,
        help="Override color depth (terminal mode only)",
    )
    parser.add_argument(
        "--data-format",
        choices=["json", "junit-xml", "sarif", "lcov"],
        default="json",
        help="Format of the data file (default: json)",
    )
    parser.add_argument(
        "--stream",
        action="store_true",
        help="Progressive output: reveal template chunks with a brief delay",
    )
    parser.add_argument(
        "--stream-delay",
        type=float,
        default=0.02,
        metavar="SECONDS",
        help="Delay between stream chunks (default: 0.02s, requires --stream)",
    )
    parser.add_argument(
        "--explain",
        action="store_true",
        help="Show which compile-time optimizations were applied",
    )
    parser.add_argument(
        "--error-format",
        choices=["text", "json"],
        default="text",
        help=(
            "How to report template errors on stderr (default: text). "
            "'json' writes one kida.error/1 object with code, message, file, line, "
            "column, hint, and a source excerpt, for agents and checkers."
        ),
    )
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Set template variables (repeatable). Values are parsed as JSON if valid, "
        "otherwise kept as strings. Examples: --set count=42 (int), --set name=hello (string), "
        '--set items=\'["a","b"]\' (list). To force a string that looks like JSON: --set x=\'"42"\'.',
    )


def _add_extract(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "template_dir",
        type=Path,
        help="Root directory to scan for templates",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="FILE",
        help="Write output to FILE instead of stdout",
    )
    parser.add_argument(
        "--ext",
        action="append",
        default=None,
        metavar=".EXT",
        help="File extensions to scan (default: .html .kida .txt .xml). Repeatable.",
    )


def _add_readme(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "root",
        nargs="?",
        type=Path,
        default=Path(),
        help="Project root directory (default: current directory)",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="FILE",
        help="Write to file instead of stdout",
    )
    parser.add_argument(
        "--preset",
        choices=["default", "minimal", "library", "cli"],
        default=None,
        help="Built-in template preset (default: auto-detected from project type)",
    )
    parser.add_argument(
        "--template",
        type=Path,
        default=None,
        metavar="FILE",
        help="Path to a custom Kida template (overrides --preset)",
    )
    parser.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Override detected values (value is parsed as JSON, falls back to string). Repeatable.",
    )
    parser.add_argument(
        "--depth",
        type=int,
        default=2,
        help="Directory tree depth (default: 2)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="dump_json",
        help="Dump auto-detected context as JSON instead of rendering",
    )


def _add_components(parser: argparse.ArgumentParser) -> None:
    locations = parser.add_mutually_exclusive_group(required=True)
    locations.add_argument(
        "template_dir",
        nargs="?",
        type=Path,
        help="Root directory passed to FileSystemLoader",
    )
    locations.add_argument(
        "--root",
        action="append",
        default=[],
        dest="template_roots",
        type=str,
        metavar="NAMESPACE=PATH",
        help="Explicit namespaced template root; repeat for multi-root inspection",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output as JSON for machine consumption",
    )
    parser.add_argument(
        "--filter",
        type=str,
        default=None,
        dest="filter_name",
        metavar="NAME",
        help="Filter components by name (case-insensitive substring match)",
    )


def _add_manifest(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "template_dir",
        type=Path,
        help="Root directory passed to FileSystemLoader",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        metavar="FILE",
        help="Write manifest to FILE instead of stdout",
    )
    parser.add_argument(
        "--data",
        type=Path,
        default=None,
        metavar="FILE",
        help="JSON file mapping template names to context dicts",
    )
    parser.add_argument(
        "--search",
        action="store_true",
        help="Output a search manifest instead of a raw capture manifest",
    )


def _add_diff(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "old_manifest",
        type=Path,
        help="Path to the old manifest JSON file",
    )
    parser.add_argument(
        "new_manifest",
        type=Path,
        help="Path to the new manifest JSON file",
    )


def _add_compile(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "roots",
        nargs="+",
        type=Path,
        help="Template root directories passed to FileSystemLoader",
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="Directory for the precompiled bytecode cache",
    )


def _add_syntax(parser: argparse.ArgumentParser) -> None:
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--json",
        action="store_true",
        dest="syntax_json",
        help="Write the kida.syntax/1 manifest to stdout",
    )
    mode.add_argument(
        "--prompt",
        action="store_true",
        help="Write an agent cheat sheet of at most 80 lines",
    )


def _add_fmt(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="Files or directories to format",
    )
    parser.add_argument(
        "--indent",
        type=int,
        default=2,
        help="Spaces per indentation level (default: 2)",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check formatting without modifying files (exit 1 if changes needed)",
    )


# (command name, one-line help, argument configurator)
_COMMANDS = (
    ("check", "Parse all templates under a directory (syntax + loader resolution)", _add_check),
    (
        "compile",
        "Compile templates into a bytecode cache (JSON report on stdout)",
        _add_compile,
    ),
    ("render", "Render a template to stdout", _add_render),
    ("extract", "Extract translatable messages from templates into a .pot file", _add_extract),
    ("readme", "Generate a README from auto-detected project metadata", _add_readme),
    ("components", "List all def components across templates", _add_components),
    ("manifest", "Render templates and output a capture manifest as JSON", _add_manifest),
    ("diff", "Semantic diff between two render manifests", _add_diff),
    ("fmt", "Auto-format Kida template files", _add_fmt),
    ("syntax", "Print the Kida syntax manifest for agents", _add_syntax),
)


def build_parser() -> argparse.ArgumentParser:
    """Build the stable public command and flag tree."""
    parser = argparse.ArgumentParser(prog="kida", description="Kida template engine CLI")
    parser.add_argument(
        "--version",
        "-V",
        action="store_true",
        help=(
            "Print the Kida version and dialect id, then exit. "
            "Add --json for kida.version/1, including dialect_digest."
        ),
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, help_text, configure in _COMMANDS:
        configure(commands.add_parser(name, help=help_text))
    return parser


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse public CLI arguments without importing any command implementation."""
    return build_parser().parse_args(argv)
