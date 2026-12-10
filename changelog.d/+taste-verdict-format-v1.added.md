Added `kida.taste`: the frozen v1 verdict format that the design-perception plugin
emits (JSON Schema at `schemas/taste/v1/verdict.schema.json`, a zero-dependency
`TasteVerdict` dataclass, and a validator), an append-only JSONL verdict log, a
`python -m kida.taste` CLI to validate and append verdicts, and an experimental
candidate-rule stub. Nothing in the template engine uses it yet.
