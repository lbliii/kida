<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: examples

Owns: code: `examples/` · tests: `tests/test_examples.py` · docs: `examples/README.md`, `site/content/docs/tutorials/`
- Runnable examples remain listed, importable, dependency-isolated, and aligned with preferred Kida usage. — `uv run pytest tests/test_examples.py -q`
- Examples teach Kida patterns rather than legacy shortcuts and call out block-scoped set, no super, and slot-in-call migration traps.
- Terminal, markdown, framework, and CI examples remain aligned with their surface contracts.
