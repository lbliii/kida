# Downstream consumer

A package that depends on kida-templates, most importantly Chirp and Furatena, plus Milo CLI through the CI canaries.

## Sub-features

- Public API snapshot, classification, and release contract.
- Diagnostics contract (codes, JSON/SARIF shapes).
- Chirp and Furatena test suites as integration checks.

## How to get to it (user POV)

A downstream maintainer upgrades kida-templates and runs their own tests; a Kida maintainer checks the public API snapshot and downstream suites before release.

## Driving it with persona_checks.py

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py downstream --chirp /Users/lbeezr/Developer/chirp --furatena /Users/lbeezr/Developer/furatena
~~~

Runs Kida's contract suites, then builds temporary detached downstream worktrees, swaps in this Kida checkout, and runs their suites.

## Gotchas

- Chirp's origin is the fork lbeezr/chirp; upstream/main is preferred.
- Furatena's ci-fast list is read from its Makefile.
- Compare downstream failures with origin/main's kida before blaming the branch.
