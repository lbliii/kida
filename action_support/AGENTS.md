<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Steward: action

Owns: code: `action_support/`, `action.yml` · tests: `tests/action/` · docs: `site/content/docs/usage/github-action.md`
- Release-note collection preserves markers, issues, dependencies, commits, placeholders, pagination, and actionable failure context. — `uv run pytest tests/action tests/templates/test_github_report_contracts.py -q`
- Action support validates its typed report payload before templates consume it. — `uv run pytest tests/action tests/templates/test_github_report_contracts.py -q`
- GitHub data collection is read-only, paginated, range-validated, and checked against the report contract before rendering.
- Malformed responses, missing refs, and divergent ranges fail with actionable context rather than partial reports.
