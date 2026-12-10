<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: cli

Owns: code: `src/kida/_cli/`, `src/kida/cli.py`, `src/kida/__main__.py` · tests: `tests/test_cli.py`, `tests/test_cli_command_modules.py`, `tests/test_check_diagnostic_formats.py` · docs: `site/content/docs/reference/cli.md`
- CLI subcommands, flags, lazy command modules, and exit behavior remain intentional. — `uv run pytest tests/test_cli.py tests/test_cli_command_modules.py tests/test_cli_components.py tests/test_check_diagnostic_formats.py -q`
- Text, JSON, and SARIF diagnostics preserve equivalent codes, facts, coordinates, ordering, and safe edits. — `uv run pytest tests/test_cli.py tests/test_cli_command_modules.py tests/test_cli_components.py tests/test_check_diagnostic_formats.py -q`
- Commands own their flags and handlers without eager-loading unrelated command modules.
- Machine output preserves codes, fields, coordinates, sorting, and stdout/stderr boundaries.
