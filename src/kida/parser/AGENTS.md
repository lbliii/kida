<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: syntax

Owns: code: `src/kida/lexer.py`, `src/kida/parser/`, `src/kida/formatter.py` · tests: `tests/test_kida_lexer_comprehensive.py`, `tests/test_kida_parser_edge_cases.py`, `tests/test_kida_modern_syntax.py` · docs: `site/content/docs/syntax/`
- Unified endings, scoping, defs, regions, calls, slots, yield, expressions, and migration traps retain parser coverage. — `uv run pytest tests/test_kida_lexer_comprehensive.py tests/test_kida_parser_edge_cases.py tests/test_kida_modern_syntax.py tests/test_definition_toplevel_check.py tests/test_explicit_closer_documentation.py -q`
- Malformed source fails early with the correct location and actionable syntax error. — `uv run pytest tests/test_kida_lexer_comprehensive.py tests/test_kida_parser_edge_cases.py tests/test_kida_modern_syntax.py tests/test_definition_toplevel_check.py tests/test_explicit_closer_documentation.py -q`
- Unified end, block-scoped set, top-level defs/regions, call/slot/yield composition, and exact source locations remain deliberate language rules.
- A syntax change crosses lexer, parser, nodes, compiler, formatter, analysis, malformed-source tests, and docs before it is complete.
- Do not move a parse-time error to runtime for convenience.
