<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: nodes

Owns: code: `src/kida/nodes/` · tests: `tests/test_kida_parser_edge_cases.py`, `tests/test_compiler_expr_dispatch.py` · docs: `site/content/docs/advanced/compiler.md`
- AST node shapes remain constructible by the parser and consumable by compiler dispatch with source metadata intact. — `uv run pytest tests/test_kida_lexer_comprehensive.py tests/test_kida_parser_edge_cases.py tests/test_kida_modern_syntax.py tests/test_definition_toplevel_check.py tests/test_explicit_closer_documentation.py -q`
- New fields preserve source coordinates and have a parser, compiler, formatter, analysis, and test story.
- New node kinds are public language design and require stop-and-ask review.
