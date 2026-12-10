<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: tests

Owns: code: `tests/` · tests: `tests/` · docs: `docs/stability-gate.md`
- The full test corpus and focused safety suites remain executable through repository-supported commands. — `make test`
- Change tests only after deciding whether code or expectation is authoritative.
- Safety and concurrency regressions use adversarial or synchronized proof rather than sleeps, tolerance growth, or snapshot churn.
