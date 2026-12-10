# Component-call diagnostics and catalog snippets

**Status:** Implemented for the parser hint and today's `kida components --json` row. The versioned `kida.component-catalog` envelope stays design-only until #383.

**Issues:** #394 (this change), #383 (stable catalog schema, not done here), chirp #1111 (app-level agent context; consumes this shape).

## What shipped

`{% include "activity.html", tool="x", result=y %}` and
`{% include "activity.html" tool="x" %}` are `K-PAR-007`
(`include does not take arguments`). The suggestion names
`{% from "<template>" import <component> %}` and
`{{ <component>(tool=..., result=...) }}`.

The parser does not load the included template, so it cannot know the
`{% def %}` name. `<component>` is that placeholder. A non-string template
expression uses `"<template>"`. `...` is a placeholder for a value, not the
Kida exclusive-range token. There is no `safe_edit`: rewriting the include
into an import plus a call is not unambiguous.

`{% include "file.html" with var=value %}` is still `K-PAR-001` with the
existing `{% let %}` hint. Valid `with context`, `without context`, and
`ignore missing` modifiers are unchanged.

## Catalog shape other agents should read

Today's machine row is one JSON object from `kida components <dir> --json`,
or one object in the `components` array when `--root` reports diagnostics.
Human text output does not include these strings.

| Field | Type | Meaning |
| --- | --- | --- |
| `import` | string | `{% from "<template>" import <name> %}` |
| `call` | string | `{{ name(...) }}`, or a `{% call %}...{% end %}` skeleton when the component has a slot |

`<template>` is the row's `template` value, already quoted and escaped as a
Kida string. For a single directory that is the path relative to the scanned
root (`activity.html`, `components/card.html`). For `--root`, it is the
logical loader name, including the namespace (`framework/components.html`).
One row imports one `{% def %}`. A file with two defs produces two rows.

`call` lists every declared parameter as `name=...`, then `*<vararg>` and
`**<kwarg>` when present. Required and optional parameters are not marked
inside the string; `params[].required` is the source of truth. Named slot
blocks follow the `slots` array order. A default slot adds a `...` body
line. Scoped slot parameters are not in the skeleton.

```json
{
  "name": "activity_row",
  "template": "activity.html",
  "import": "{% from \"activity.html\" import activity_row %}",
  "call": "{{ activity_row(tool=..., result=...) }}"
}
```

```json
{
  "name": "card",
  "template": "card.html",
  "slots": ["header"],
  "has_default_slot": true,
  "import": "{% from \"card.html\" import card %}",
  "call": "{% call card(title=...) %}\n  {% slot header %}...{% end %}\n  ...\n{% end %}"
}
```

```json
{
  "name": "flex",
  "template": "flex.html",
  "vararg": "items",
  "kwarg": "attrs",
  "import": "{% from \"flex.html\" import flex %}",
  "call": "{{ flex(title=..., *items, **attrs) }}"
}
```

## How this maps to the #383 design record

`tests/fixtures/component_catalog/v1-design.json` is still
`fixture_status: design-only` and `contract_version: 1`. This change adds
two known facts on each component object:

| v1 field | Evidence | Do not confuse with |
| --- | --- | --- |
| `import` | `component-row.import` | `imports`, which is still the unknown import-edge fact |
| `call` | `component-row.call` | `documentation.examples`, which is still unknown |

Chirp #1111 should read `import` and `call` by those names on whichever
object it projects: today's CLI row, or a `kida.component-catalog` v1
component once #383 promotes that envelope. Do not store the paste-ready
tag in `imports`. Do not rename the fields to `import_snippet` or
`snippets.import` without updating both this note and the CLI.

The strings are additive. Existing fields and their meanings are unchanged.
No schema version bump is part of #394; #383 owns versioning, unknown
facts, and the public envelope.

## Downstream pilot

```text
No downstream pilot: no stable accessible consumer exists for an additive feature, with a public replacement fixture, the evidence gap, and the intended future consumer named;
replacement proof: uv run pytest tests/test_kida_parser_edge_cases.py tests/test_check_diagnostic_formats.py tests/test_cli_components.py tests/test_component_catalog_contract_design.py tests/test_diagnostics_contract.py tests/test_multi_root_inspection.py -q;
affected contracts: K-PAR-007 suggestion for include-with-arguments (previously K-PAR-001); additive kida components --json fields import and call.
```

The intended consumer is Chirp #1111, which was not implemented when this
landed. Kida's golden rows are the public fixture until that command exists.
Valid templates do not change behavior.
