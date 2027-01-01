---
title: "Kida CLI commands for checking and rendering templates"
description: "Choose a command to check, format, render or inspect a template from the terminal."
draft: false
weight: 35
lang: en
type: doc
tags:
  - reference
  - cli
  - check
  - render
  - fmt
  - components
  - readme
  - extract
  - syntax
keywords:
  - kida check
  - kida render
  - kida fmt
  - kida components
  - kida readme
  - kida extract
  - kida compile
  - kida syntax
  - command line
  - template validation
icon: terminal
nav_title: "CLI Reference"
---

# Kida CLI commands for checking and rendering templates

Kida ships ten subcommands: `check`, `compile`, `render`, `fmt`, `components`, `readme`, `extract`, `manifest`, `diff`, and `syntax`. All are available through the `kida` entry point or `python -m kida`. `kida --version` (`-V`) prints the installed version, and `kida --version --json` prints the `kida.version/1` document (version, Python, free-threading, `dialect_id`, and `dialect_digest`).

```bash
kida <command> [options]
```

## Contract Status

The public CLI contract is the set of subcommands and flags documented here.
Output text can become clearer, but machine-readable JSON shapes for
`check --format json`, `components --json`, `readme --json`, `manifest`, and
`compile` should only change deliberately with docs and changelog updates when
behavior changes. `kida compile` prints a `kida.precompile/1` report. `syntax --json` should only change deliberately with docs and changelog updates
when behavior changes. The syntax manifest's `dialect_digest` is the sha256 of
its canonical JSON. Agents cache on that digest.

The stable Python entry point is `kida.cli:main`. Command implementations are
loaded lazily after argparse selects a subcommand, so importing the entry point
does not load diagnostic, formatting, extraction, README, manifest, syntax, or render
command machinery. The private `kida._cli` package is an implementation detail,
not an additional programmatic API.

## kida check

Parse all `.html` templates under a directory. Reports syntax errors, loader resolution failures, and optional lint checks.

```bash
kida check <template_dir> [flags]
kida check --root <namespace>=<directory> [--root ...] [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `template_dir` | Root directory passed to `FileSystemLoader`. All `*.html` files are scanned recursively. |

**Flags:**

| Flag | Description |
|------|-------------|
| `--strict` | Fail on bare `{% end %}` closers. Requires explicit `{% endif %}`, `{% endblock %}`, `{% endcall %}`, etc. |
| `--strict-warnings` | Treat `K-WARN-*` template warnings as errors. `--strict` still only checks unified closers. |
| `--validate-calls` | Validate macro call sites against `{% def %}` signatures. Reports unknown parameters and missing required parameters. Duplicate keyword arguments are rejected earlier as parser errors. |
| `--a11y` | Check templates for accessibility issues (missing `alt` attributes, heading order, etc.). |
| `--typed` | Type-check templates against `{% template %}` declarations. |
| `--lint-fragile-paths` | Suggest `./` relative paths for same-folder include, extends, embed, and import statements so folder moves stay zero-edit. Programmatic `FragilePathIssue` records expose `K-PATH-001`; CLI text remains unchanged. |
| `--template-root PATH\|PACKAGE:PATH` | Extra search root used only to resolve parents, includes, and imports. Repeat to add several roots. `PATH` is a directory; `PACKAGE:PATH` loads templates from an installed package. The checked directory stays first, so application templates still win. Cannot be combined with `--root`. |
| `--rendered-block NAME` | Register a block name that callers render with `render_block()`. Repeat for several names. K-WARN-003 skips those names. |
| `--format {text,json,sarif}` | Select human text, Kida diagnostics JSON v1, or SARIF 2.1.0 output. Defaults to `text`. |
| `--root NAMESPACE=PATH` | Inspect an explicitly namespaced root. Repeat for multiple roots; cannot be combined with `template_dir`. |

### Examples

Basic syntax check:

```bash
kida check templates/
```

Strict mode with call validation:

```bash
kida check templates/ --strict --validate-calls
```

Full lint pass (all checks enabled):

```bash
kida check templates/ --strict --validate-calls --a11y --typed --lint-fragile-paths
```

Check application pages while resolving a framework parent from another root:

```bash
kida check src/app/web/pages \
  --template-root chirp:templates \
  --rendered-block title_oob \
  --rendered-block sidebar_oob \
  --strict-warnings
```

Validate explicit framework and application roots:

```bash
kida check \
  --root framework=framework/templates \
  --root app=app/templates \
  --validate-calls
```

Multi-root template identifiers are stable and namespaced, such as
`framework/components/card.html`. Cross-root imports use that full identifier.
Root order does not create an implicit override: duplicate namespaces or
logical identifiers are `K-TPL-005` configuration errors. JSON and SARIF retain
the logical identifier as the diagnostic path and add `owner` and
`source_path` metadata.

### Output format

Errors and warnings print to stderr, one per line:

```
layouts/base.html: unexpected tag 'endblock'
partials/nav.html:12: strict: unified {% end %} closes 'if' — prefer {% endif %}
components/card.html:8: a11y/img-alt [WARNING]: <img> missing alt attribute
```

`--validate-calls` diagnostics use stable `K-CMP-*` codes:

```
components/page.html:12: K-CMP-001: Call to 'card' — missing required: title
components/page.html:18: K-CMP-002: type: card() param 'count' expects int, got str ('many')
```

Text output goes to stderr. JSON and SARIF go to stdout, so either machine
format can be redirected without mixing in human progress text:

```bash
kida check templates/ --typed --a11y --format json > diagnostics.json
kida check templates/ --strict --format sarif > diagnostics.sarif
```

The JSON envelope is versioned by `schema_version` and includes the resolved
`root`, ordered `diagnostics`, severity `summary`, `partial` collection status,
and `exit_code`. Its published schema is
[`schemas/diagnostics/v1/check.schema.json`](https://github.com/lbliii/kida/blob/main/schemas/diagnostics/v1/check.schema.json).
Each diagnostic always includes its stable code, category, severity, message,
path/range, optional suggestion and safe edit, related locations, confidence,
notes, documentation URL, source snippet, and metadata. Kida source columns are
zero-based in JSON; SARIF columns are converted to SARIF's one-based convention.

Machine-readable findings are deterministically ordered by validation phase,
path, range, code, and message. Exact duplicates with the same code, path,
range, and message are emitted once. A failed template does not stop the rest
of the directory scan; `partial: true` records that at least one requested
analysis could not be completed.

Diagnostic confidence describes the kind of evidence behind a finding:

- `proven` means parsing or static analysis established the finding.
- `conservative` means static analysis intentionally chose the safe warning
  when it could not rule a problem out.
- `runtime-only` means the fact came from execution and cannot be claimed as a
  compile-time proof.
- `unknown` means the producer has not classified its evidence yet.

Exit status is `0` when there are no findings, `1` when any enabled check emits
a finding, and `2` for an invalid invocation or template root. Severity labels
do not change this existing check policy.

In JSON and SARIF modes, strict unified-closer findings include a safe edit for
the exact `end` keyword plus a source snapshot. Python tooling can apply those
fixes with `kida.diagnostics.apply_safe_edits()`, which rejects stale or
overlapping edits before changing source. Human text output remains unchanged.

## kida compile

Compile every reachable template under one or more roots into a bytecode cache. Prints a `kida.precompile/1` JSON report on stdout. A syntax or load error is one row in that report. The other templates are still written, and the process exits 1. The cache directory receives a sorted manifest with no timestamps and one bytecode file per successful template.

```bash
kida compile <root> [<root>...] --out DIR
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `root` | Template directory passed to `FileSystemLoader`. Repeat to search several roots. |

**Flags:**

| Flag | Description |
|------|-------------|
| `--out DIR` | Directory for the precompiled cache. Required. |

The report looks like this:

```json
{
  "schema": "kida.precompile/1",
  "abi": "py314t_kida0_14_0_ast2_warn1",
  "templates": [
    {"name": "bad.html", "error": "..."},
    {"name": "index.html", "source_hash": "..."}
  ]
}
```

Static `include`, `extends`, `import`, and `embed` targets are compiled too. A name written as `./page.html` is stored as `page.html`. At runtime, load that directory with `BytecodeCache(directory, readonly=True)` and `auto_reload=False`. The loader then uses the manifest's template name and ABI tag and does not hash the source. A missing entry or an ABI mismatch raises `PrecompiledCacheError`. Pass `on_mismatch="recompile"` to compile that template in memory instead. A readonly cache never writes.

Template sources stay in the bundle so error excerpts still work. `--omit-sources` is a size tradeoff and is not implemented yet.

Chirp (or another host) owns the check that every route template appears in the manifest. `kida compile` does not know which routes exist.

## kida render

Render a single template to stdout. Supports HTML and terminal rendering modes.

```bash
kida render <template> [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `template` | Path to the template file to render. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `--data FILE` | none | JSON file providing template context variables. |
| `--data-str JSON` | none | Inline JSON string providing template context variables. |
| `--mode {html,terminal,markdown}` | `html` | Rendering mode. `terminal` enables ANSI styling and width-aware layout. |
| `--width INT` | auto | Override terminal width (terminal mode only). |
| `--color {none,basic,256,truecolor}` | auto | Override color depth (terminal mode only). |
| `--data-format {json,junit-xml,sarif,lcov}` | `json` | Format of the data file. |
| `--set KEY=VALUE` | none | Set template variables (repeatable). Values are parsed as JSON if valid, otherwise kept as strings. |
| `--explain` | off | Show which compile-time optimizations were applied. |
| `--stream` | off | Progressive output: reveal template chunks with a brief delay. |
| `--stream-delay SECONDS` | `0.02` | Delay between stream chunks. Requires `--stream`. |

### Examples

Render with inline data:

```bash
kida render page.html --data-str '{"title": "Hello"}'
```

Render from a JSON file in HTML mode:

```bash
kida render page.html --data context.json --mode html
```

Terminal mode with explicit width and color:

```bash
kida render dashboard.html --width 120 --color 256
```

Streaming output:

```bash
kida render report.html --data stats.json --stream --stream-delay 0.05
```

## kida fmt

Auto-format Kida template files. Accepts individual files or directories (scans for `*.html` recursively).

```bash
kida fmt <paths...> [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `paths` | One or more files or directories to format. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `--indent INT` | `2` | Spaces per indentation level. |
| `--check` | off | Check formatting without writing changes. Exits `1` if any file would be reformatted. |

### Examples

Format all templates in a directory:

```bash
kida fmt templates/
```

Format specific files with 4-space indent:

```bash
kida fmt layouts/base.html partials/nav.html --indent 4
```

CI check (no writes, non-zero exit on drift):

```bash
kida fmt templates/ --check
```

## kida components

List all `{% def %}` components across templates in a directory. Useful for auditing component libraries and generating documentation.

```bash
kida components <template_dir> [flags]
kida components --root <namespace>=<directory> [--root ...] [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `template_dir` | Root directory passed to `FileSystemLoader`. All `*.html` files are scanned recursively. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `--json` | off | Output as JSON for machine consumption. |
| `--filter NAME` | none | Filter components by name (case-insensitive substring match). |
| `--root NAMESPACE=PATH` | none | Inspect an explicitly namespaced root. Repeat for multiple roots; cannot be combined with `template_dir`. |

### Examples

List all components:

```bash
kida components templates/
```

Filter by name:

```bash
kida components templates/ --filter card
```

Machine-readable output:

```bash
kida components templates/ --json
```

Inspect multiple explicitly owned component roots:

```bash
kida components \
  --root framework=framework/templates \
  --root app=app/templates \
  --json
```

Multi-root JSON rows add `owner` and resolved `source_path` fields while
retaining the existing component metadata fields. Configuration failures return
an object containing `components`, structured `diagnostics`, and `partial`.

### Output format

Human-readable output groups by template file:

```
components/card.html
  def card(title: str, variant: str = ...)
    slots: (default), actions

components/nav.html
  def nav_link(href: str, label: str)

2 component(s) found.
```

JSON output produces an array of objects with `name`, `template`, `lineno`,
`params`, `slots`, `has_default_slot`, `depends_on`, `vararg`, `kwarg`,
`import`, and `call` fields. Each param includes `name`, `annotation`,
`has_default`, and `required`.

`import` and `call` are paste-ready strings generated from the component
signature. `import` is `{% from "<template>" import <name> %}`, where
`<template>` is that row's `template` value (a `namespace/relative` loader
name when `--root` is used). `call` is `{{ name(...) }}` when the component
has no slots, or a `{% call name(...) %}...{% end %}` skeleton when it does.
Every declared parameter appears as `name=...`, followed by `*<vararg>` and
`**<kwarg>` when those exist. Named slot blocks follow the `slots` array.
`...` is a placeholder for a value, not a Kida expression. These two fields
are additive. They are not the component's import edges, and they do not
include scoped-slot parameters. Human-readable output is unchanged.

## kida manifest

Render templates with capture instrumentation and emit a render manifest as
JSON. Frameworks can use this to track rendered block fragments and context
keys.

```bash
kida manifest <template_dir> [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `template_dir` | Root directory passed to `FileSystemLoader`. All `*.html` and `*.kida` files are scanned recursively. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `-o`, `--output FILE` | stdout | Write manifest JSON to a file. |
| `--data FILE` | none | JSON object mapping template names to context dictionaries. |
| `--search` | off | Output a search manifest instead of the raw capture manifest. |

## kida diff

Compare two render manifests and report added, removed, and changed fragment
content hashes.

```bash
kida diff <old_manifest> <new_manifest>
```

**Positional arguments:**

| Argument | Description |
|----------|-------------|
| `old_manifest` | Path to the previous manifest JSON file. |
| `new_manifest` | Path to the new manifest JSON file. |

## kida readme

Auto-generate a README from project metadata. Detects project structure from `pyproject.toml`, filesystem, and git, then renders a styled markdown README using Kida's own template engine.

```bash
kida readme [root] [flags]
```

**Positional argument:**

| Argument | Default | Description |
|----------|---------|-------------|
| `root` | `.` (current directory) | Project root directory to scan. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `-o, --output FILE` | stdout | Write to file instead of stdout. |
| `--preset {default,minimal,library,cli}` | auto-detected | Built-in template preset. Auto-detected from project type if not specified. |
| `--template FILE` | none | Path to a custom Kida template (overrides `--preset`). |
| `--set KEY=VALUE` | none | Override detected values (repeatable). Value is parsed as JSON, falls back to string. |
| `--depth INT` | `2` | Directory tree depth for project scanning. |
| `--json` | off | Dump auto-detected context as JSON instead of rendering. |

### Examples

Generate a README for the current project:

```bash
kida readme
```

Write to a file with a specific preset:

```bash
kida readme -o README.md --preset library
```

Override detected values:

```bash
kida readme --set description="A fast template engine" --set license=MIT
```

Inspect detected metadata:

```bash
kida readme --json
```

Use a custom template:

```bash
kida readme --template .github/readme.kida -o README.md
```

### Presets

| Preset | Best For |
|--------|----------|
| `default` | General projects with standard structure |
| `minimal` | Small projects or packages |
| `library` | Python libraries with API documentation focus |
| `cli` | CLI tools with command documentation focus |

### Python API

```python
from kida.readme import detect_project, render_readme

# Auto-detect metadata
ctx = detect_project(root_path, depth=2)

# Render with a preset
md = render_readme(root_path, preset="library")

# Render with custom template and overrides
md = render_readme(
    root_path,
    template=Path("custom.kida"),
    context={"description": "Override"},
)
```

## kida extract

Extract translatable messages from templates into a `.pot` (PO Template) file for internationalization workflows.

```bash
kida extract <template_dir> [flags]
```

**Positional argument:**

| Argument | Description |
|----------|-------------|
| `template_dir` | Root directory to scan for templates. |

**Flags:**

| Flag | Default | Description |
|------|---------|-------------|
| `-o, --output FILE` | stdout | Write output to file instead of stdout. |
| `--ext .EXT` | `.html .kida .txt .xml` | File extensions to scan (repeatable). |

### Examples

Extract messages to stdout:

```bash
kida extract templates/
```

Write to a `.pot` file:

```bash
kida extract templates/ -o messages.pot
```

Scan only `.html` and `.kida` files:

```bash
kida extract templates/ --ext .html --ext .kida
```

## kida syntax

Print the dialect manifest agents use to see which Kida syntax is valid. Both forms are generated from the same parser and runtime registries, so a new tag or filter cannot render without an entry.

```bash
kida syntax --json
kida syntax --prompt
```

One of `--json` or `--prompt` is required.

**Flags:**

| Flag | Description |
|------|-------------|
| `--json` | Write `kida.syntax/1` to stdout. Keys are sorted, there is no timestamp, and the text ends with a newline. |
| `--prompt` | Write an agent cheat sheet of at most 80 lines. It leads with the traps (`include` does not take arguments, closers are `{% end %}`, there is no `namespace()`), then the statement shapes. |

The sheet tells the agent to run `kida components <root> --json` for paste-ready `import` and `call` strings. It does not copy the component catalog.

`dialect_digest` on `kida --version --json` is the sha256 of the canonical syntax JSON (sorted keys, no extra whitespace). The human-readable `--version` line still names the dialect id (`kida-1`) and does not compute the digest. The JSON Schema is `schemas/syntax/v1/syntax.schema.json`. A later [Plume](https://github.com/lbliii/plume) file format reuses this manifest to tell an agent exactly which Kida syntax is valid.

## Exit Codes

| Code | Meaning |
|------|---------|
| `0` | Success. No errors or formatting drift. |
| `1` | One or more problems found (`check`, `compile`), render failure, or formatting drift (`fmt --check`). |
| `2` | Invalid input: path not found, bad JSON data, or unknown command. |

## See Also

- [[docs/reference/configuration|Configuration Reference]] — environment and loader options
- [[docs/reference/filters|Filters Reference]] — built-in filters
- [[docs/reference/api|API Reference]] — Python API for `Environment`, `FileSystemLoader`, and templates
