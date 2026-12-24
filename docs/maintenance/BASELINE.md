# Maintenance Baseline (60-Day GitHub Actions Snapshot)

Captured on **2026-12-24** from lbliii/kida GitHub Actions history for runs created 2026-10-25 through 2026-12-24 (1037 runs). The newest run is from 2026-12-21 11:35 UTC (6:35 AM ET); most activity falls between 2026-12-06 and 2026-12-21. Use this for weekly flaky-test, CI-speed, and tech-debt maintenance.

## 1. CI workflow duration baseline (p50 / p90)

Durations are measured from run_started_at to updated_at for completed runs with conclusion success or failure.

| Workflow | Event | Sampled (success+failure / all) | Created window (UTC) | Success / Failure / Cancelled | Reruns (attempt > 1) | p50 | p90 |
|---|---|---:|---|---|---:|---:|---:|
| CI | pull_request | 136/139 | 2026-12-06 .. 2026-12-21 | 127 / 9 / 3 | 1 | 2.6m (159s) | 3.5m (210s) |
| CI | push | 79/89 | 2026-12-06 .. 2026-12-21 | 79 / 0 / 10 | 0 | 2.7m (161s) | 3.2m (193s) |
| CI | schedule | 9/9 | 2026-10-25 .. 2026-12-20 | 9 / 0 / 0 | 0 | 3.7m (222s) | 3.8m (228s) |
| Deploy to GitHub Pages | pull_request | 69/69 | 2026-12-13 .. 2026-12-21 | 64 / 5 / 0 | 4 | 1.8m (108s) | 2.5m (148s) |
| Deploy to GitHub Pages | push | 88/89 | 2026-12-06 .. 2026-12-21 | 88 / 0 / 1 | 0 | 1.8m (109s) | 2.6m (157s) |
| Downstream canaries | pull_request | 139/139 | 2026-12-06 .. 2026-12-21 | 139 / 0 / 0 | 0 | 1.4m (86s) | 2.1m (127s) |
| Downstream canaries | push | 79/89 | 2026-12-06 .. 2026-12-21 | 79 / 0 / 10 | 0 | 1.2m (73s) | 2.1m (124s) |
| Downstream canaries | schedule | 9/9 | 2026-10-26 .. 2026-12-21 | 9 / 0 / 0 | 0 | 1.6m (97s) | 2.1m (124s) |
| Steward network | pull_request | 148/148 | 2026-12-06 .. 2026-12-21 | 147 / 1 / 0 | 0 | 0.2m (10s) | 0.4m (25s) |
| Steward network | push | 89/89 | 2026-12-06 .. 2026-12-21 | 89 / 0 / 0 | 0 | 0.2m (10s) | 0.3m (15s) |
| AMP Review | pull_request | 148/148 | 2026-12-06 .. 2026-12-21 | 148 / 0 / 0 | 0 | 0.2m (13s) | 0.4m (24s) |
| Release Notes | release | 6/6 | 2026-12-06 .. 2026-12-20 | 6 / 0 / 0 | 0 | 0.3m (21s) | 0.4m (24s) |
| Upload Python Package | release | 6/6 | 2026-12-06 .. 2026-12-20 | 6 / 0 / 0 | 0 | 1.6m (96s) | 2.0m (121s) |

Cancelled push runs come from the concurrency group cancelling superseded runs on main.

## 2. Flaky-test and flaky-job inventory

Signals: reruns (attempt > 1), and failures that do not track a code change.

### A. Reruns

| Date (UTC) | Run ID | Workflow | Attempt 1 failure | Later attempt |
|---|---|---|---|---|
| 2026-12-15 | 49676594101 | Deploy to GitHub Pages (PR) | build: "Install the isolated Furatena publisher" | passed |
| 2026-12-15 | 49452638740 | Deploy to GitHub Pages (PR) | same publisher install step | passed |
| 2026-12-16 | 49699106754 | Deploy to GitHub Pages (PR) | same publisher install step | passed |
| 2026-12-20 | 50638629103 | Deploy to GitHub Pages (PR) | same publisher install step ("No solution found when resolving dependencies") | passed |
| 2026-12-21 | 50727349112 | CI (PR #483) | "Fuzz (seeded random)": tests/test_plume_style_fuzz.py::TestNearValidPages::test_misspelled_record_field_names_the_field (DID NOT RAISE UndefinedError) | failed again |

### B. Other failures (deterministic for their branch, or environment)

| Date (UTC) | Run ID | Workflow | Failure |
|---|---|---|---|
| 2026-12-06 | 47671562893 | CI (PR) | Pytest: CLI usage snapshot assertions (cursor/cli-public-argparse-7d38) |
| 2026-12-10 | 48608750111 | CI (PR) | tests/test_internal_imports.py::test_production_tree_matches_the_baseline; ruff format |
| 2026-12-12 | 49001634707 | CI (PR) | tests/test_terminal_colors.py (3 tests) |
| 2026-12-12 | 49002819404 | CI (PR) | 2 strict XPASS findings in tests/test_plume_limits_fuzz.py; random fuzz job |
| 2026-12-12 | 49013056476, 49015831080 | CI (PR) | xdist "Different tests were collected between gw0 and gwN" |
| 2026-12-12 | 49021727018 | CI (PR) | random fuzz: tests/test_plume_limits_fuzz.py misspelled-field tests |
| 2026-12-13 | 49165839972, 49165840019 | Steward network, CI (PR) | steward network check; tests/stewards/test_steward_tools.py |
| 2026-12-17 | 50180742420 | Deploy to GitHub Pages (PR) | publisher install: "No solution found when resolving dependencies" |
| 2026-12-20 | 50634746092, 50638677261, 50685155434 | Deploy to GitHub Pages (PR) | publisher install dependency resolution |
| 2026-12-20 | 50634962647 | Deploy to GitHub Pages (PR) | "Check theme screenshots and keyboard controls" (locator not visible) |

### C. Main after merge

No CI run on push to main failed in the window (79 success, 10 cancelled). PR #483 (docs publisher pin only) failed "Fuzz (seeded random)" on both attempts and was merged; the main run after merge (50728517088) passed that job. The job seeds Hypothesis from github.run_id (KIDA_FUZZ_SEED), so PR and main runs explore different inputs. That makes this a seed-dependent finding, not proof of nondeterminism; it needs a root-cause look with the failing example replayed.

### Top candidates

1. **Pages "Install the isolated Furatena publisher"** - 8 failed runs in the window, 4 of which passed on rerun; dependency resolution against published packages.
2. **Fuzz (seeded random)** - random seed per run; failures on 2026-12-12 and on PR #483 (2026-12-21), including misspelled-field tests that expected UndefinedError.
3. One-off: "Check theme screenshots and keyboard controls" on a docs PR.

## 3. CI parity (pull request vs push to main)

- .github/workflows/tests.yml (CI) runs on pull_request and push to main. The same jobs run for both: preflight, Pytest + Coverage, Type Check (ty), Frozen bundle (ubuntu, macos), Thread Safety, Async Tests, Fuzz (seeded random), and Benchmark Regression.
- Differences by event: "Release Collector Integration" runs only on pull_request (renders release notes to the step summary). "Full Test Suite" (slow-tests), "Full Benchmarks", the 25-run randomized thread stress, and the free-threaded debug-runtime stress run only on schedule or workflow_dispatch. PR comment posting is PR-only. None of these makes PR CI weaker than push CI.
- Downstream canaries, Steward network, and Pages also run on both events. merge_group is not configured.
- The main-protection ruleset requires a pull request but lists no required status checks and no merge queue. PR #483 merged with its CI failing on "Fuzz (seeded random)".
- **Recommendation:** no workflow change is needed for PR-vs-push parity. Consider adding required status checks (for example "Pytest + Coverage (3.14t)", "preflight", and "Fuzz (seeded random)") to the ruleset so a red PR cannot merge. Any ruleset change is the owner's decision. TODO(lawrence): decide whether CI checks should be required on main.
