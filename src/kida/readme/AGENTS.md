<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: readme

Owns: code: `src/kida/readme/` · tests: `tests/test_readme.py` · docs: `site/content/docs/reference/cli.md`
- README presets, metadata detection, syntax snippets, dry-run, and overwrite behavior remain deterministic and current. — `uv run pytest tests/test_readme.py -q`
- Generated examples compile and teach current patterns.
- Metadata detection remains local and handles missing/malformed project state; overwrite requires explicit intent.
