---
name: verify-kida-downstream
description: Verify Kida from the downstream consumer persona - Kida's public API contract suites, and Chirp's and Furatena's test suites run against this Kida checkout in temporary worktrees.
---

# Verify Kida - Downstream Consumer Persona

Status: proven end to end on 31c53c2 (Chirp upstream/main b2508da1: 7367 passed, 130 skipped; Furatena origin/main e24438a5 ci-fast, 97 paths: 1181 passed).

Downstream packages depend on kida-templates: Furatena pins kida-templates>=0.16.1,<0.17 and Chirp pins kida-templates>=0.12.0 (as of 2026-12-24). CI also runs report-only downstream canaries for Milo CLI, Chirp, and Furatena at pinned commits (.github/workflows/downstream-canaries.yml).

## Deterministic check (pass/fail gate)

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py downstream --chirp /Users/lbeezr/Developer/chirp --furatena /Users/lbeezr/Developer/furatena --run-id <run-id>
~~~

1. Kida public API snapshot, classification, diagnostics, and release contract suites pass.
2. For each downstream path given: create a detached temporary worktree of upstream/main (or origin/main), run uv sync --group dev, install this Kida checkout editable with uv pip install --no-deps -e, and confirm the downstream environment imports kida from this checkout.
3. Chirp: uv run --no-sync pytest -m "not slow". Furatena: the ci-fast pytest paths read from Furatena's Makefile, with -m "not browser".
4. Remove the temporary worktrees.

Without --chirp or --furatena, that downstream is skipped and the report notes the skip.

Evidence: .verify-artifacts/downstream/<run-id>/ (report.md, kida-public-contract-tests.txt, chirp-tests.txt, furatena-tests.txt).

## Advisory critique rubric (report only, not a gate)

- **Upgrade clarity:** would downstream maintainers learn about behavior changes from CHANGELOG.md fragments?
- **Canaries:** did the report-only downstream canaries pass on the PR?
- **Pin ranges:** does the change require downstreams to move their kida-templates pins?

See [../features/downstream.md](../features/downstream.md).
