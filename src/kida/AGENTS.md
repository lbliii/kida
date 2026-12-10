<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: public

Owns: code: `src/kida/*.py` · tests: `tests/test_public_api_snapshot.py`, `tests/test_markup_security.py`, `tests/test_kida_stress_test.py` · docs: `README.md`, `CLAUDE.md`, `SECURITY.md`, `site/content/docs/reference/api.md`
- Every top-level export is classified exactly once and public signatures remain snapshotted. — `uv run pytest tests/test_public_api_snapshot.py tests/test_public_api_classification.py tests/test_public_diagnostics.py tests/test_release_contract.py -q`
- Strict undefined, safe-string, autoescape, and sandbox public behavior stays explicit and tested. — `uv run pytest tests/test_sandbox_fuzz.py tests/test_markup_security.py tests/test_strict_mode.py -q`
- The built wheel imports, renders, exposes CLI metadata, and enforces sandbox denial without undeclared dependencies. — `uv run python scripts/package_smoke.py`
- Public exports, signatures, ErrorCode values, strict defaults, loaders, sandbox types, and worker APIs change intentionally and together.
- Compiled templates are immutable; render buffers are local; environment registries are copy-on-write; shared caches are lock-guarded.
- Do not add module-level mutable state without an immutability, lock, or ContextVar story.
- SandboxedEnvironment reduces capability but does not isolate adversarial code; suspected escapes follow the private reporting protocol in SECURITY.md before public disclosure.
