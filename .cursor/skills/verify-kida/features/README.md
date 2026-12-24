# verify-kida feature map

Maintained verification source for Kida, organized by persona. Each persona has a deterministic pass/fail check (scripts/verify/persona_checks.py <persona>) and an advisory critique rubric that never blocks on its own.

## Isolation and safety

- Kida verification starts no server and uses no port. Never touch port 8140.
- Store proof artifacts in .verify-artifacts/<persona>/<run-id>/ (gitignored).
- Downstream runs use detached temporary worktrees; never modify the Chirp or Furatena checkouts.

## Driving conventions

- Run with PYTHON_GIL=0 and NO_COLOR=1 so output is deterministic.
- Drive the kida CLI and the public Python API, not private internals.
- Write fixture templates into temporary directories.

## Proof and skip reporting

- Record persona, commit SHA, command, and artifact path with every proof.
- Report skipped or unproven surfaces explicitly.

## Feature entry contract

Each persona feature file starts with an H1 title and one-paragraph summary, followed by exactly four H2 sections: Sub-features, How to get to it (user POV), Driving it with persona_checks.py, Gotchas.

## Personas

- [Template author](./author.md) - CLI, syntax, inheritance, filters, diagnostics.
- [Framework integrator](./integrator.md) - Python API, loaders, caching, async, free-threading.
- [Security reviewer](./security.md) - autoescape, sandbox, path traversal.
- [Downstream consumer](./downstream.md) - public API contract, Chirp and Furatena suites.
