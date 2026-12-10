<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: compiler

Owns: code: `src/kida/compiler/` · tests: `tests/test_kida_compile_validation.py`, `tests/test_partial_eval.py`, `tests/test_block_recompile.py` · docs: `site/content/docs/advanced/compiler.md`
- Generated Python AST preserves output, escaping placement, block semantics, and source-attributed errors. — `uv run pytest tests/test_kida_compile_validation.py tests/test_compiler_analysis_phases.py tests/test_partial_eval.py tests/test_block_recompile.py tests/test_fstring_coalescing.py -q`
- Partial evaluation folds only deterministic pure work and preserves behavior when optimization does not apply. — `uv run pytest tests/test_kida_compile_validation.py tests/test_compiler_analysis_phases.py tests/test_partial_eval.py tests/test_block_recompile.py tests/test_fstring_coalescing.py -q`
- Nested slot callbacks remain normal callable scopes when an outer block body is transformed from append operations to stream yields. — none
- Only pure deterministic expressions fold at compile time.
- Full, block, streaming, async, inherited, and non-HTML paths cannot silently receive different codegen semantics.
- Hot-path edits carry output proof and benchmark evidence or a bounded no-benchmark reason.
- Add a nested call/yield case to the render-surface parity corpus before changing sync-to-stream callback handling.
- Do not hide source-map or output regressions behind snapshot churn.
