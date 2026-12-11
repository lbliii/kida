<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: taste

Owns: code: `src/kida/taste/`, `schemas/taste/` · tests: `tests/taste/` · docs: `docs/taste/`
- The taste verdict v1 schema, its examples, and the kida.taste dataclass and validator agree; v1 changes only by adding v2. — `uv run pytest tests/taste -q`
- The v1 verdict schema is frozen: additions or breaking changes ship as v2 with a migration path, never by editing v1.
- kida.taste stays zero-dependency and keeps no module-level mutable state; the verdict log is append-only local state.
