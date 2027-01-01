"""Implementation of ``kida check``."""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse
    from pathlib import Path

    from kida.inspection import TemplateRoot

from kida._cli.common import write_stderr, write_stdout


def execute(
    template_dir: Path | None,
    *,
    template_roots: tuple[TemplateRoot, ...] = (),
    strict: bool,
    validate_calls: bool,
    a11y: bool,
    typed: bool,
    lint_fragile_paths: bool,
    strict_warnings: bool,
    output_format: str,
    extra_template_roots: tuple[str, ...] = (),
    rendered_blocks: tuple[str, ...] = (),
) -> int:
    """Collect diagnostics once and present the selected canonical surface."""
    from kida._diagnostic_renderers import (
        render_check_json,
        render_check_sarif,
        render_check_text,
    )

    if template_roots:
        if extra_template_roots:
            write_stderr("kida check: --template-root cannot be combined with --root")
            return 2
        from kida.diagnostics import DiagnosticOptions
        from kida.inspection import collect_root_check_result

        result = collect_root_check_result(
            template_roots,
            environment=None,
            options=DiagnosticOptions(
                strict=strict,
                validate_calls=validate_calls,
                a11y=a11y,
                typed=typed,
                lint_fragile_paths=lint_fragile_paths,
                strict_warnings=strict_warnings,
            ),
            rendered_blocks=rendered_blocks,
        )
    else:
        if template_dir is None:
            write_stderr("kida check: provide TEMPLATE_DIR or at least one --root")
            return 2
        from kida.diagnostic_collection import collect_check_diagnostics

        result = collect_check_diagnostics(
            template_dir,
            strict=strict,
            validate_calls=validate_calls,
            a11y=a11y,
            typed=typed,
            lint_fragile_paths=lint_fragile_paths,
            strict_warnings=strict_warnings,
            extra_template_roots=extra_template_roots,
            rendered_blocks=rendered_blocks,
        )
    match output_format:
        case "text":
            rendered = render_check_text(result)
            if rendered:
                write_stderr(rendered, end="")
        case "json":
            write_stdout(render_check_json(result), end="")
        case "sarif":
            write_stdout(render_check_sarif(result), end="")
        case _:
            raise ValueError(f"unsupported check format: {output_format}")
    return result.exit_code


def run(args: argparse.Namespace) -> int:
    """Adapt parsed arguments to the check executor."""
    import argparse

    from kida._cli.roots import parse_template_root

    try:
        roots = tuple(parse_template_root(value) for value in args.template_roots)
    except argparse.ArgumentTypeError as exc:
        write_stderr(f"kida check: {exc}")
        return 2
    return execute(
        args.template_dir,
        template_roots=roots,
        strict=args.strict,
        validate_calls=args.validate_calls,
        a11y=args.a11y,
        typed=args.typed,
        lint_fragile_paths=args.lint_fragile_paths,
        strict_warnings=args.strict_warnings,
        output_format=args.output_format,
        extra_template_roots=tuple(args.extra_template_roots),
        rendered_blocks=tuple(args.rendered_blocks),
    )
