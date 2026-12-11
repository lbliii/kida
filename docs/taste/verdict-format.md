# Taste verdict format, v1 (frozen)

**Status:** v1 is frozen. Its shape never changes. Anything additive or breaking ships as v2 with a migration path, the same rule as Kida's AMP and diagnostic schemas.

A **verdict** is one design-perception rule's answer for one component on one route. The design-perception plugin writes one verdict per answered check, as one compact JSON object per line, to a local JSONL log. Other tools read the log: Sunwell's live-workspace gate, the taste engine's candidate-rule stub, and later the weekly pass-rate metric.

- Schema: `schemas/taste/v1/verdict.schema.json` (JSON Schema 2020-12, `$id` `https://github.com/lbliii/kida/schemas/taste/v1/verdict.schema.json`)
- Python mirror: `kida.taste.TasteVerdict` (frozen dataclass), `kida.taste.validate_verdict`
- Examples: `schemas/taste/v1/examples/valid/` and `schemas/taste/v1/examples/invalid/` (every file is exercised by `tests/taste/`)

## Fields

Required (all ten must be present; `route` and `screenshot_ref` may be `null`):

| Field | Type | Meaning |
|---|---|---|
| `schema_version` | integer, always `1` | Format version. |
| `rule_id` | string `<skill>.<check>`, kebab-case, at most 100 chars | Stable id of the check, for example `color-theory.semantic-color`. The part before the dot must equal `skill`. |
| `skill` | kebab-case string | The design-perception skill that produced the verdict, for example `color-theory`. |
| `severity` | `info`, `minor`, `major` or `blocker` | How much a non-pass matters. `pass` is always `info`; `warn` and `fail` are `minor`, `major` or `blocker`. |
| `component` | string, 1 to 200 chars | The element judged, as the UI names it: `#run-button`, `composer`. |
| `route` | string or `null` | The route or screen it was seen on. `null` for a token or specimen with no route. |
| `screenshot_ref` | string or `null` | A path relative to the log's folder, an absolute path, or a `file://` or `https://` URL. `null` when the verdict came from code or a checked-in capture only. |
| `verdict` | `pass`, `warn` or `fail` | The outcome. |
| `rationale` | string, 1 to 2000 chars | One or two sentences quoting the real element and the evidence. |
| `timestamp` | RFC 3339 UTC string ending in `Z` | When the verdict was reached, for example `2026-12-10T22:15:04.512Z`. |

Optional (omit when unused; no other fields are allowed):

| Field | Type | Meaning |
|---|---|---|
| `level` | `primitive`, `component`, `layout`, `view` | Perception-loop level the component was judged at. |
| `layer` | `structure`, `experience`, `signal` | Layer the skill belongs to. |
| `applicable` | boolean, default `true` | `false` records the hard gate's "not applicable (reason)" answer. The verdict must be `pass` and the rationale carries the reason. Pass-rate metrics skip these. |
| `run_id` | string | Groups the verdicts of one perception-loop pass. |
| `plugin_version` | semver string | design-perception version that emitted it, for example `0.4.0`. |

The checks JSON Schema can express are in the schema file. One more is enforced only by `kida.taste`: the `rule_id` prefix must equal `skill`.

## The log

- One verdict per line, UTF-8, compact JSON, newline-terminated. Blank lines are ignored.
- Append-only. Writers open with `O_APPEND` and write each line in one call, so concurrent agents do not interleave lines.
- Default location: `.taste/verdicts.jsonl` in the project being reviewed. `TASTE_VERDICT_LOG` overrides it. The log is local state and is never uploaded; add `.taste/` to the project's ignore file.
- Readers must reject a line that does not validate and report its line number; they must not skip it silently.

## Using it

Write with the CLI (Kida's checkout or install on the path):

```bash
python -m kida.taste append --rule-id color-theory.semantic-color --verdict fail --severity major \
  --component "state indicator" --route /workbench --screenshot shots/workbench-light.png \
  --level primitive --layer experience --rationale "Warning and danger are both purple."
python -m kida.taste validate          # check the default log
```

Or in Python: `append_verdict(TasteVerdict(...))` and `read_verdicts(path)`. Or write the JSON line yourself and run `validate` afterwards; the format, not the tool, is the contract.

## Reading it: the hard-gate view

The hard gate says no recommendation ships unless every applicable layer has a logged answer for that element and level. In verdict terms, for a component and route, a reader (such as Sunwell's workspace gate) can check:

1. each of `structure`, `experience`, `signal` has at least one verdict with `applicable` true or an explicit `applicable: false` answer, and
2. no verdict is `fail` at severity `major` or `blocker`.

That policy belongs to the reader. The format only guarantees the facts are there.

## Open questions for Lawrence

- Severity names (`info/minor/major/blocker`) are a proposal; they map onto the backlog's P0/P1/P2 as blocker/major/minor if wanted. Say so before this merges, because the enum is frozen once it ships.
- "Not applicable" is carried as `applicable: false` plus `pass`, so pass-rate stays honest. The alternative is a fourth verdict value; the brief asked for exactly pass, warn and fail.

