<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: utils

Owns: code: `src/kida/utils/` · tests: `tests/test_markup_security.py`, `tests/test_template_keys.py`, `tests/test_workers.py` · docs: `site/content/docs/usage/escaping.md`, `site/content/docs/advanced/workers.md`
- Surface-specific safe strings, escaping, template keys, aliases, and traversal checks retain focused proof. — `uv run pytest tests/test_markup_security.py tests/test_template_keys.py tests/test_lru_cache_concurrency.py tests/test_workers.py tests/test_junit_xml.py tests/test_lcov.py tests/test_sarif.py -q`
- LRU caches, worker decisions, and JUnit/LCOV/SARIF parsers remain synchronized, deterministic, and malformed-input aware. — `uv run pytest tests/test_markup_security.py tests/test_template_keys.py tests/test_lru_cache_concurrency.py tests/test_workers.py tests/test_junit_xml.py tests/test_lcov.py tests/test_sarif.py -q`
- Markup, Styled, and Marked preserve surface-specific trust protocols.
- Path resolution is structured and traversal-safe; caches and worker helpers carry lock and GIL reasoning.
- Malformed JUnit, LCOV, and SARIF input fails with actionable context.
