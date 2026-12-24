<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->

# Agent Constitution — Kida

Ordinary work: this map plus the scoped map on the path you change.
Do not open `.stewards/PROTOCOL.md` or `.stewards/manifest.toml` unless the task is an explicit review/audit or steward-network maintenance.

## Commands

- `make preflight` runs `make lint`, `make format-check`, runtime-import, internal-import, and template-privacy checks, then `make ty`.
- `uv run pytest` is the suite. `make verify-stability` is the release gate. `uv run pytest tests/stewards -q` checks these maps.
- `uv run python .stewards/project.py --check` and `uv run python .stewards/verify.py --coverage`.

## Gotchas

- `dependencies = []` is the release contract. Framework imports stay inside contrib function bodies.
- `{% set %}` is block-scoped; `{% let %}` is template-wide. `{% end %}` closes every block; explicit closers are accepted.
- There is no `super()`, `{% macro %}`, or `{% fill %}`. Use `{% def %}` and `{% slot %}` inside `{% call %}`.
- Top-level-only defs/regions and unknown call-parameter errors are features.
- SandboxedEnvironment is defense-in-depth, not an isolation boundary.
- `site/public/` is generated. Do not add noqa, type-ignore, or silent-exception escapes to pass a gate.

## Pointers

- Nested maps are generated from `.stewards/manifest.toml` and name the check command for that scope.
- Syntax and migration: `site/content/docs/`. Start at `docs/contributor-factory.md`.
- Pilot policy: `docs/downstream-pilot-policy.md`. Reports: `SECURITY.md`. Review: `.stewards/PROTOCOL.md`.
- Principles: `docs/PRODUCT.md`, `docs/DESIGN.md`, `SECURITY.md`. Verify skill: `.cursor/skills/verify-kida/SKILL.md` (Codex symlink at `.agents/skills/verify-kida`).
