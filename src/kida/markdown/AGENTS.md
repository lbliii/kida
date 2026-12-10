<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: markdown

Owns: code: `src/kida/markdown/`, `src/kida/environment/markdown.py` · tests: `tests/markdown/` · docs: `site/content/docs/usage/github-action.md`
- Markdown escaping, safe strings, filters, components, and CLI rendering remain fixture-backed and GitHub-readable. — `uv run pytest tests/markdown -q`
- Markdown is not plain-text escaping and never inherits ANSI- or HTML-only assumptions.
- Tables, details, code blocks, safe strings, and report markers stay fixture-backed.
