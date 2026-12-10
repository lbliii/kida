<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: terminal

Owns: code: `src/kida/terminal/`, `src/kida/environment/terminal.py` · tests: `tests/terminal/`, `tests/test_terminal_colors.py` · docs: `docs/terminal-api-contract.md`, `site/content/docs/usage/terminal-rendering.md`
- ANSI-aware width, truncation, wrapping, tables, colors, and Unicode fallback remain correct. — `uv run pytest tests/terminal tests/test_terminal_colors.py -q`
- Terminal environments, TTY capabilities, live rendering, and non-TTY degradation remain stable and thread-safe. — `uv run pytest tests/terminal tests/test_terminal_colors.py -q`
- Visible width is not Python string length; truncation, wrapping, tables, and alignment remain ANSI-aware.
- NO_COLOR, FORCE_COLOR, TTY/non-TTY, color depth, Unicode fallback, and concurrent live updates remain explicit contracts.
