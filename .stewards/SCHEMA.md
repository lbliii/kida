# Steward Manifest Schema

`.stewards/manifest.toml` is the source of truth for generated `AGENTS.md`
maps. Stable repository knowledge belongs in the manifest; generated maps stay
small enough for ordinary task context.

The root map renders `commands`, `gotchas`, and `pointers` only. Nested maps
render ownership, invariant lines, and guardrails. Root maps stay at or under
40 lines. Nested maps stay at or under 15 lines. `max_active_bytes` (24 KiB)
still bounds the active ancestor chain.

Each `[check.<id>]` registers an exact command and an existing proof location.
Optional `proof_contains` text prevents a check from being wired to an
unrelated file merely because the path exists.

Each `[[steward]]` owns one generated map and may declare code, test, and docs
paths, guardrails, and typed graph edges to other stewards. Edges stay in the
manifest; they are not rendered onto the maps.

Each `[[invariant]]` is `machine` or `none`:

- `machine` names a registered check through `enforced_by`. Use it only when
  that check's command is a test, lint, or hook that enforces the statement.
- `none` records an invariant with no enforcing command. An optional
  `evidence_file` and `anchor` still have to exist.

Generated nested maps inline the machine-check command. Ordinary agents should
not open this manifest or the protocol merely to translate check identifiers.

Validate with:

```bash
python .stewards/project.py --check
python .stewards/verify.py --coverage
```
