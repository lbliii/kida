<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: github

Owns: code: `.github/workflows/`, `.github/kida-templates/` · tests: `tests/templates/test_github_report_contracts.py`, `tests/test_downstream_canary.py` · docs: `docs/stability-gate.md`, `docs/downstream-pilot-policy.md`, `docs/marketplace-listing.md`
- CI retains one authoritative Ty lane, repository-wide Ruff, raw failure output, rendered reports, and supported setup inputs. — `uv run pytest tests/action tests/templates/test_github_report_contracts.py -q`
- Report-only downstream canaries stay least-privilege, fork-safe, source-pinned, GIL-disabled, and multi-surface. — `uv run pytest tests/test_downstream_canary.py -q`
- Release events, curated release bodies, Python publishing, Pages, artifacts, and floating action tags retain their fail-loud contract. — `uv run pytest tests/action tests/templates/test_github_report_contracts.py -q`
- The authoritative CI lanes keep raw failures visible alongside rendered reports.
- Scheduled free-threading stress preserves pinned seeds, GIL-disabled provenance, and debug-runtime semantics without overstating sanitizer coverage.
- Release, publish, package, Pages, marketplace, and floating action-tag workflows preserve least privilege, artifact provenance, and fail-loud preconditions.
- Downstream canaries are report-only and never substitute for change-specific pilot evidence.
