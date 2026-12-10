<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: environment

Owns: code: `src/kida/environment/`, `src/kida/extensions.py` · tests: `tests/test_kida_environment.py`, `tests/test_relative_template_resolution.py`, `tests/test_template_aliases.py` · docs: `site/content/docs/reference/configuration.md`, `site/content/docs/extending/`
- Environment filters, tests, globals, extensions, and mode factories preserve copy-on-write isolation and defaults. — `uv run pytest tests/test_kida_environment.py tests/test_relative_template_resolution.py tests/test_template_aliases.py tests/test_kida_filters.py -q`
- Loaders preserve aliases and relative resolution while rejecting traversal and explaining missing templates. — `uv run pytest tests/test_kida_environment.py tests/test_relative_template_resolution.py tests/test_template_aliases.py tests/test_kida_filters.py -q`
- Filters, tests, and globals use copy-on-write registration rather than shared in-place mutation.
- File and package resolution reject traversal and preserve aliases, relative lookup, and actionable TemplateNotFoundError suggestions.
- Optional integrations stay absent from minimal imports.
