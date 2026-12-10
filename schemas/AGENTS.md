<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: schemas

Owns: code: `schemas/` · tests: `tests/templates/test_amp_schema_contracts.py`, `tests/test_check_diagnostic_formats.py` · docs: `site/content/docs/usage/amp.md`
- AMP and diagnostic v1 payloads validate against versioned schemas with stable enums, required fields, and template routing. — `uv run pytest tests/templates/test_amp_schema_contracts.py tests/test_check_diagnostic_formats.py -q`
- Required fields, enums, severity, confidence, privacy, and fallback behavior remain versioned contracts.
- Breaking shapes create a new version and migration path rather than mutating v1 in place.
