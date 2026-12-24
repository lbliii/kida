# Kida Product Principles

What "good" means for Kida, so contributors and coding agents share the same bar. Grounded in README.md, docs/product-positioning.md, SECURITY.md, docs/stability-gate.md, CONTRIBUTING.md, and AGENTS.md.

## What Kida is

Kida (published as kida-templates, imported as kida) is a server-side component system for Python: "Server-side components for Python—typed, composable, and checked before render" (docs/product-positioning.md). It renders HTML, terminal, Markdown, and CI-report output from templates with typed def props, named slots, and static validation. It is pure Python with no runtime dependencies (dependencies = [] in pyproject.toml is the release contract) and targets Python 3.14+, including free-threaded 3.14t. It is a dependency of Furatena (kida-templates>=0.16.1,<0.17 on Furatena origin/main) and Chirp (kida-templates>=0.12.0 on Chirp upstream/main). The package classifier says Beta.

## Core priorities (in order)

1. **Correctness first, then performance.** Rendered output, escaping, inheritance, block rendering, and error reporting must be right before they are fast. Benchmark Regression in CI guards performance after correctness.
2. **Safe by default.** Autoescape is on by default; safe is the explicit opt-out. SandboxedEnvironment is defense-in-depth, not an isolation boundary (SECURITY.md).
3. **Errors that locate and explain.** Diagnostics carry an error code, file, line, and column, plus suggestions such as "Did you mean" and fixes (CONTRIBUTING.md: new warnings and errors need an ErrorCode and source location where possible).
4. **Surface parity.** HTML, terminal, Markdown, and CI-report surfaces must stay in parity (CONTRIBUTING.md).
5. **Downstream stability.** Public API changes need a changelog fragment or release note (CONTRIBUTING.md). Downstream canaries run Milo CLI, Chirp, and Furatena against the checkout (report only).

## Merge bar

- **BLOCKER:** any deterministic check in .cursor/skills/verify-kida/SKILL.md fails; escaping or sandbox regressions; broken or less precise diagnostics; public API or downstream (Chirp, Furatena) test failures caused by the change.
- **FOLLOW-UP:** advisory critique findings and issues already present on origin/main.

## Open product questions

- TODO(lawrence): Confirm the performance budgets (render throughput, cold start) that should gate merges, beyond the CI Benchmark Regression threshold.
- TODO(lawrence): Confirm whether the downstream canaries should become blocking instead of report-only.
- TODO(lawrence): Confirm which Kida surfaces (HTML, terminal, Markdown, CI reports) matter most for the next release.
