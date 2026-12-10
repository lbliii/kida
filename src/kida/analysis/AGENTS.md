<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: analysis

Owns: code: `src/kida/analysis/`, `src/kida/diagnostics.py`, `src/kida/_diagnostic_adapters.py` · tests: `tests/analysis/`, `tests/test_analysis_error_codes.py`, `tests/test_validate_call_types.py` · docs: `site/content/docs/advanced/analysis.md`, `site/content/docs/advanced/type-checking.md`
- Static findings preserve stable codes, source facts, structured formats, and actionable suggestions. — `uv run pytest tests/analysis tests/test_analysis_error_codes.py tests/test_validate_call_types.py tests/test_check_diagnostic_formats.py -q`
- Call, type, purity, context, privacy, a11y, and path analysis remains conservative and agrees with executable semantics. — `uv run pytest tests/analysis tests/test_analysis_error_codes.py tests/test_validate_call_types.py tests/test_check_diagnostic_formats.py -q`
- Diagnostics include stable codes, template/source location, structured facts, and a next action.
- Analysis never accepts a construct the parser/compiler rejects and never marks unknown side effects pure.
