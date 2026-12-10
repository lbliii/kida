<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: site

Owns: code: `site/config/`, `site/content/` · tests: `tests/test_docs_install_snippets.py`, `tests/test_explicit_closer_documentation.py` · docs: `site/content/docs/`, `site/content/releases/`
- Published install, migration, syntax, framework, and free-threading guidance matches tested package and language behavior. — `uv run pytest tests/test_docs_install_snippets.py tests/test_explicit_closer_documentation.py -q`
- Reference docs distinguish stable contracts from advanced/internal hooks.
- Generated site output is never edited as source and performance claims cite benchmark platform and command.
