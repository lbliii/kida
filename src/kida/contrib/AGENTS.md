<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: contrib

Owns: code: `src/kida/contrib/` · tests: `tests/contrib/`, `tests/test_examples.py` · docs: `site/content/docs/usage/framework-integration.md`, `site/content/docs/tutorials/`
- Django, Flask, and Starlette adapters remain optional, thin, diagnosable, path-safe, and sync/async compatible. — `uv run pytest tests/contrib tests/test_examples.py -q`
- Framework imports are guarded and adapters remain thin compositions of Environment, loader, and Template contracts.
- Adapters preserve Kida diagnostics, async behavior, escaping, and path safety rather than inventing framework-only semantics.
