# Taste engine: plans (not built)

Only the verdict format (`verdict-format.md`) is frozen. The candidate-rule stub (`kida.taste.propose_candidates`) is experimental. Everything below is a plan, not code.

## 1. Candidate rules to approved rules

Today: `python -m kida.taste candidates` lists rules with at least 3 non-pass verdicts across at least 2 distinct (component, route) sites, always with status `pending-approval`.

Next:
1. An approval store: `.taste/rules.jsonl`, append-only, one line per decision (`candidate_id`, `decision` approve or reject, `decided_by`, `timestamp`, `note`). A candidate with no decision stays pending. Nothing is approved automatically, and the engine never writes a decision on Lawrence's behalf.
2. `python -m kida.taste review` prints pending candidates with their sample rationales and screenshots, and records a decision when Lawrence gives one.
3. Version the rule-store shape (`taste.rule/1`) before anything reads it.

## 2. Kida component defaults and lint

Goal: a rule Lawrence approved becomes something Kida enforces, so the next first draft already follows it.

- **Defaults.** An approved rule may carry a `default`: a token or component prop value (for example `state-warning: amber`, `state-danger: red`). Kida reads approved defaults at environment build time and applies them to `{% def %}` components whose parameters name the same token. This needs an explicit design pass with the compiler and environment stewards, because compiled templates are immutable and registries are copy-on-write; defaults must resolve once, at build time.
- **Lint.** An approved rule may carry a `check` that `kida check` runs: a static check over the template AST and the `analysis` roles and a11y passes (for example "a component rendering a `warning` state must not use the danger token"). Checks emit ordinary Kida diagnostics, so no new output format is needed.
- **Ownership.** Defaults and lint touch Kida's compiler, environment and analysis stewards. This stream will propose the interface in a design note and wait for those owners rather than editing their files.
- **Order.** Defaults for tokens first (lowest risk), lint rules second, component-level defaults last.

## 3. Weekly first-draft pass rate

Definition: over a calendar week (Monday 00:00 to Sunday 24:00 America/New_York), for verdicts with `applicable` true, pass rate is `pass / (pass + warn + fail)`. The first-draft rate counts only the first perception-loop pass of each `run_id` on each (component, route), so later iterations do not inflate it.

Plan:
1. `kida.taste.metrics.pass_rate(verdicts, week)` returns the rate overall and per skill, plus the count behind each number (a rate over 3 verdicts is shown as 3 verdicts, not as a trend).
2. `python -m kida.taste report --week 2026-W50` prints it as a table.
3. Sunwell's weekly status can read the same function once its stream wants the number; no schema change is needed because `run_id`, `applicable` and `timestamp` are already in v1.
4. A "first pass" marker is derived from timestamp order within a `run_id`, not stored.

