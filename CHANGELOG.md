# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.17.1] - 2027-01-01

### Added

- `Environment(rendered_blocks=...)` and `env.register_rendered_block(name)` record block names that callers render with `render_block()`, so frameworks can mark HTMX out-of-band regions and skip K-WARN-003 for those names.
- `kida check` accepts repeatable `--template-root PATH|PACKAGE:PATH` so parents from another package resolve, and repeatable `--rendered-block NAME` so checker environments can register blocks rendered by `render_block()`.
- `render_stats()` now also records `unique_templates_executed`, the count of distinct template names whose bodies ran. `templates_executed` still counts every include, extends, and uncached import execution.

### Fixed

- K-WARN-003 no longer treats a child `{% block %}` as dead when a caller renders it by name. Compile-time warnings and `kida check` share one analysis. Register those names with `Environment(rendered_blocks=...)` or `env.register_rendered_block(name)`, or suppress one site with `{# kida: noqa: K-WARN-003 #}`. The warning now says the block only renders via `render_block()`.


## [0.17.0] - 2026-12-31

**The bytecode cache ABI tag changed. Rebuild sealed or precompiled template bundles with Kida 0.17.0 before deploying this version.** Old bundles are rejected because they no longer match the runtime.

### Added

- Opt-in `kida.render_stats()` counts render work: `imports_requested`, `imports_cached`, `templates_executed`, `macro_wrappers_built`, and `includes_resolved`. Use it as a context manager to write render-cost budget tests. `kida.get_render_stats()` returns the active collector.
- New import lint warning `K-WARN-004` reports duplicate imports of the same source template in one file.
- New import lint warning `K-WARN-005` reports `with context` imports without an inline justification.
- `Environment(strict_warnings=True)` and `kida check --strict-warnings` treat `K-WARN-*` warnings as errors.

### Fixed

- `{% from ... import ... %}` and local `{% def %}` calls no longer leave a reference cycle between the render context and compiled component closures. Repeated renders can reclaim that state by refcounting instead of waiting for cyclic GC.

## [0.16.2] - 2026-12-31

### Fixed

- Per-render template lookup and import caches now keep the live environment and check identity on every hit. A garbage-collected environment can no longer leak a cached template or import to a later object that reused the same `id()`.
- Imported macros no longer call `inspect.signature()` on every render. Kida reads `_outer_ctx` from the stable code object, reuses `MacroWrapper._needs_outer_ctx` when present, and inspects signatures only for non-Python callables.
- `Template.render()` skips slow-render timing, clock reads, and `KIDA_SLOW_RENDER_MS` lookups until the host configures logging on `kida.render`.

### Changed

- Repeated `{% include %}` lookups and context-free macro imports are cached for the duration of a render. Imported namespaces skip wrapping environment globals, `Markup.split` builds safe pieces without re-probing `__html__`, and compile-time AST location filling walks nodes with less allocation. Rendered output is unchanged.
- The repository adds persona-based verify-kida skills, principle docs, a SECURITY.md threat model section, and a CI maintenance baseline for contributors and coding agents.

## [0.16.1] - 2026-12-20

### Fixed

- Inherited fragments and template structure refresh after a parent edit or targeted cache clear. Relative references and errors inside inherited blocks use the file that defines the block.
- Automatic reload detects higher-priority in-memory overrides and file replacements that preserve size and modification time.
- Streaming preserves nested component output across synchronous and asynchronous renders.

### Changed

- Kida skips discarded diagnostics for guarded lookups and avoids repeated filesystem checks during reload. Rebuild sealed precompiled template bundles with 0.16.1 before deployment. Writable caches refresh automatically.
- The documentation now follows one menu from escaped HTML through components and fragments. The repository includes an optional Kida Verify plugin for Claude Code and Codex.

## [0.16.0] - 2026-12-18

### Added

- A child template that overrides a `{% block %}` its parent chain does not have now gets a `K-WARN-003` template warning naming the parent file and the blocks it does have, instead of silently rendering nothing for that block. The warning is recomputed when the parent changes.
- Structured logging for compiles, cache hits and misses, and slow renders; machine-readable error reports via `kida.error_report.error_to_dict()` and `kida render --error-format json`; compile errors now name templates loaded with `from_string()`; error messages are plain text when stderr is not a terminal.

### Changed

- **Breaking (opt out available):** a template that binds the same component name twice, through two `{% def %}` blocks, a `{% def %}` plus an import, or imports of one name from two templates, now fails to compile with `K-CMP-003`. The message names both sites and the files they resolve to. Before, the later binding silently won. Use `{% from "x" import name as other %}` to keep both, or set `Environment(duplicate_definitions="warn")` or `"ignore"` to keep compiling. `FileSystemLoader` and `ChoiceLoader` gain `resolve_filename()`.
- Concurrent renders using `FileSystemLoader` with automatic reload can now check cached template files in parallel. Kida rechecks the cache entry before reuse so an in-flight lookup respects explicit invalidation and replacement.
- Named template imports now wrap only the requested callables, avoiding signature inspection of unrelated globals and context values. Namespace imports still expose all entries.
- The README demonstrates how to render a page and a live search fragment from one template and check component calls before deployment.
- The new getting started guide shows how to check a component call. Furatena provides searchable HTML and Markdown editions.

### Fixed

- A missing variable that a block reads two or more times now reports the line of its first read; before, the hoisted lookup ran ahead of every line marker and the error had no line. `{% with %}` and `{% provide %}` bindings also report their line. A failed `{% def %}` call now reads "Component 'card' called with invalid props: missing required prop 'title'" (code `K-CMP-001`) at the call site instead of naming a compiled wrapper. Reading an attribute of a `None` value no longer blames `str`.
- Shared documentation links now include page-specific preview images on LinkedIn and X.
- Template reloads now follow what the loader resolves today. A file added to (or removed from) a higher-priority search path, such as an earlier `FileSystemLoader` directory or `ChoiceLoader` entry, replaces the cached template on the next `get_template()`. A same-mtime edit that changes the file size is no longer missed. With `validate_calls=True`, a template is recompiled when a template it imports components from changes, so call-site warnings never describe an old signature. Two templates that import each other no longer recurse forever during call validation.
- `select`, `reject`, `selectattr`, and `rejectattr` now apply comparison tests (`lt`, `le`, `gt`, `ge`, `ne`, `lessthan`, `greaterthan`, `in`) and `sameas`. They used to fall back to a truthiness check, so `rejectattr("age", "lt", 18)` dropped every item with a non-zero age. `sameas` now compares identity, not equality. An unknown test name, or a test that cannot compare its value (such as `lt` on `None`), now raises `TemplateRuntimeError` (`K-RUN-002`) instead of silently checking truthiness.
- `sum`, `min`, `max`, and `unique` with `attribute=` now read dict keys, as `map(attribute=...)` always did. `{{ rows | sum(attribute="n") }}` over `[{"n": 1}, {"n": 14}]` gave `0` and now gives `15`; `unique(attribute=...)` collapsed every dict row into one. Every filter that takes `attribute=` now shares one resolver that accepts dotted paths (`"author.name"`) and integer segments (`"tags.0"`). `sum`, `min`, and `max` raise `TemplateRuntimeError` (`K-RUN-002`) for an item without the field instead of counting it as `0`; use `selectattr(field, "defined")` first to skip such items.

  The bundled Jest report template sums `perfStats.runtime` this way, so it always printed a run time of `0.0s`; it now prints the real run time.

### Security

- Template arithmetic that would build an absurdly large value now raises `SizeLimitError` (`K-RUN-018`) before the value is built. `Environment(max_int_bits=..., max_sequence_size=...)` caps `**`, integer and repetition `*`, growth by `+` and `~`, `range()` and the `center`, `indent`, `batch` and `slice` filters. The guard is on by default, with tighter defaults on `SandboxedEnvironment`. Previously `{{ 9 ** 9 ** 9 }}` grew to tens of gigabytes.


## [0.15.0] - 2026-12-12

### Added

- `kida syntax --json` writes the `kida.syntax/1` manifest generated from the parser, filter, test, global, and error registries. `kida syntax --prompt` writes an agent cheat sheet of at most 80 lines. `kida --version --json` adds `dialect_digest`, the sha256 of that manifest. A later Bangle file format can reuse the manifest to tell agents which Kida syntax is valid. (`#395`)
- Templates can be compiled ahead of time into a read-only bytecode cache. `Environment.precompile(names=None, *, cache)` walks the loader and static `include`, `extends`, `import`, and `embed` targets, writes the bytecode files and a sorted `kida.precompile/1` manifest, and returns a report that lists each syntax or missing-file error as one row. `kida compile <root>... --out DIR` prints the same report as JSON. At runtime, `BytecodeCache(directory, readonly=True)` with `auto_reload=False` loads by template name and ABI tag without hashing the source or writing. A missing entry or an ABI mismatch raises `PrecompiledCacheError`; `on_mismatch="recompile"` compiles that template in memory and still writes nothing. (`#393`)
- A Hypothesis harness fuzzes Kida the way a Plume page uses it: sandboxed, autoescaped, strict layouts rendered with typed data, at valid, near-valid, and garbage input levels, with oracles comparing whole renders with `render_block`, source compiles with the bytecode cache, and serial with concurrent renders. Known gaps are recorded as strict expected failures. Tests only.

### Changed

- `import kida` no longer loads `kida.utils.workers` or `kida.extensions`. `Extension`, `WorkerEnvironment`, and the worker-planning helpers load on first access and are the same objects as before. `from kida import X`, `from kida.utils import X`, star imports, and type checking behave as before.
- The bytecode cache ABI tag ends its Python segment with `t` on a free-threaded build (`py314t_...`) and has no `t` on a regular build (`py314_...`). Writable caches built by 0.14.0 are ignored and rebuilt; nothing needs to be cleared by hand.
- **Behavior change:** `template_metadata()`, `block_metadata()`, and `depends_on()` on a template that uses `{% extends %}` analyze that template only and no longer load the parent. Before, with no loader configured, `template_metadata()` raised; with a loader, the parent's blocks and dependencies were included. `template_metadata(follow_extends=True)` restores the merged view: the parent chain is loaded and its blocks placed underneath this template's own blocks, and the child's blocks win on a name clash. A missing parent falls back to this template's own metadata, and an extends cycle stops. `get_structure()` and `list_blocks()` still follow the parent chain.
- **Behavior change:** `depends_on()` and block dependency lists report only names read from the outside context. Names the template assigns itself (`{% let %}`, `{% set %}`, loop targets, `{% with %}` bindings, `{% def %}` parameters, slot bindings, and names imported with `{% from ... import %}`) are omitted. A name read before it is assigned is still reported, and an assignment inside an `{% if %}` or loop does not hide a later read.

### Fixed

- `Template.render_block` and `Template.render_block_stream_async` no longer raise `NameError: name '_ls' is not defined` when the template has a top-level `{% let %}` whose value depends on context or filters, such as `{% let n = xs | length %}`. Every block failed before, including blocks that never used the name. Block setup now evaluates those lets the same way a full render does.
- In the sandboxed environment, a data field named like a mutating collection method (`add`, `pop`, `append`, `update`, `clear`, `remove`, `discard`, `extend`, `insert`, `sort`, `reverse`) now renders when it is stored data: a mapping key, an instance or slot attribute, or a non-callable class attribute such as a property or namedtuple field. Mapping keys win over attributes, including for mappings that are not dict subclasses (`UserDict`, `ChainMap`, `MappingProxyType`), so `{{ item.items }}` reads the stored value instead of the bound method. Names supplied only through a custom `__getattr__`, real methods, and explicitly blocked names stay blocked. (`#422`)

## [0.14.0] - 2026-12-11

### Added

- Add `kida --version` and `kida --version --json`. The JSON document is `kida.version/1`: Kida version, Python version, free-threading, and the opaque `dialect_id`. The syntax manifest and its content digest are a separate follow-up. (`#395`)
- A differential test corpus renders shared-syntax templates with Kida and Jinja2 and fails CI on unexpected divergence. Intentional differences are listed with reasons; see docs/jinja-differential-corpus.md.
- Added `kida.taste`: the frozen v1 verdict format that the design-perception plugin
  emits (JSON Schema at `schemas/taste/v1/verdict.schema.json`, a zero-dependency
  `TasteVerdict` dataclass, and a validator), an append-only JSONL verdict log, a
  `python -m kida.taste` CLI to validate and append verdicts, and an experimental
  candidate-rule stub. Nothing in the template engine uses it yet.
- Added a report-only Furatena seam canary. It installs Furatena's locked
  dependencies, replaces only `kida-templates` with the candidate checkout, and
  runs the component-seam and packaged-layout tests. The job does not gate a
  release, and Furatena's lock stays at `kida-templates` 0.12.0.

### Changed

- `LiveRenderer` no longer writes output after `stop_auto()` returns or the context manager exits, including exit by exception. A render already in progress may finish internally, but its output is discarded. (`#377`)
- `import kida` no longer loads `kida.coverage` and `kida.render_manifest`. The nine root exports they provide (`CoverageCollector`, `CoverageResult`, `FreezeCache`, `FreezeCacheStats`, `ManifestDiff`, `RenderManifest`, `SearchEntry`, `SearchManifestBuilder`, `default_field_extractor`) load on first access and stay in `kida.__all__`; each is the same object as in its module. `from kida import X`, `from kida import *` and `dir(kida)` behave as before. This removes two modules from the basic import and render path.

### Fixed

- Kida now works inside frozen apps such as PyInstaller bundles. The automatic bytecode cache moves to a per-user cache directory when Kida is frozen or the template directory is read-only, so nothing is written inside a signed bundle and `Environment` construction no longer fails on a read-only directory. `kida.__version__` and the cache key no longer depend on package metadata, and a PyInstaller hook collects Kida's built-in templates and metadata automatically, so apps no longer need `--copy-metadata kida-templates`. `PackageLoader` now raises `TemplateNotFoundError` with a frozen-layout hint when a package's template directory is missing, instead of listing no templates. (`#392`)
- Wheels now include the built-in templates (readme presets, terminal and markdown components); earlier wheels shipped only the Python modules, so those helpers could not find their templates after a pip install.
- `reverse` on a string now returns the reversed string instead of a list of characters. Other sequences still return a reversed list.
- `selectattr` and `rejectattr` without a test now keep or drop items by the truthiness of the attribute, like Jinja, and read mapping keys as well as object attributes. Before, mapping items were never matched.
- `slice` now splits a sequence into contiguous groups like Jinja (`[1, 2, 3] | slice(2)` gives `[[1, 2], [3]]`, not `[[1, 3], [2]]`) and honors `fill_with`. The old round-robin split was never documented or tested beyond the group count. Templates that relied on it will see different groups.

### Security

- The default `tojson` output now escapes `<`, `>`, `&` and `'` as `\u003c`, `\u003e`, `\u0026` and `\u0027`, like Jinja's `htmlsafe_json_dumps`. It is safe in script blocks (including `<!--<script>`) and in single-quoted attributes. Before, only `</` was escaped. JSON parsers decode the escapes back to the same data; `tojson(attr=true)` is unchanged.


## [0.13.1] - 2026-12-10

### Added

- `{% include %}` with keyword arguments reports `K-PAR-007` and suggests
  `{% from %}`. `kida components --json` adds paste-ready `import` and `call`
  fields. (`#394`)

## [0.13.0] - 2026-12-06

### Added

- Added a runnable app-owned local-component example with typed controls, a
  product-specific scoped-slot pattern, accessible server-rendered state,
  ordinary semantic CSS, static failure proofs, and machine-readable inspection. (`#279`)
- Added a pinned Chirp downstream pilot for explicit framework and application
  component roots. The minimal pilot environment verifies CLI validation,
  deterministic discovery, source ownership, adapter rendering, and the absence
  of an ambient `chirp-ui` dependency. (`#280`)
- Added opt-in multi-root encapsulation advice with conservative `K-MOD-103`
  findings for exact single-caller pass-through components. (`#283`)
- Add a reproducible, machine-readable encapsulation-advice replay that proves
  before/after render and call parity, downstream response-boundary handling,
  false-positive/false-negative calibration, and analysis cost. (`#285`)
- Add immutable, framework-neutral adapter context to opt-in multi-root
  encapsulation advice so adapters can preserve response or public boundaries
  while exposing nested extraction candidates. (`#286`)
- Add opt-in single-template extraction-candidate diagnostics with exact spans,
  conservative contributing signals, and tentative prop and slot interfaces.
  (`#287`)
- Added opt-in, policy-neutral template shape profiles under `kida.analysis`.
  Immutable records and source/template entry points expose deterministic volume,
  depth, control-flow, loop, dynamic-expression, component-call, slot, literal
  attribute, dependency, repetition, fingerprint, and exact ownership-span facts
  without adding advice, a score, CLI behavior, or top-level exports. (`#288`)
- Add explicit namespaced multi-root inspection for `kida check`,
  `kida components`, and programmatic adapters, with deterministic ownership,
  source metadata, cross-root validation, and actionable `K-TPL-005`
  configuration diagnostics. (`#292`)
- `Template.source`, `Template.optimized_ast`, and `Template.environment` are
  read-only inspection properties. `kida check` and analysis read them instead
  of private template fields. Rendering is unchanged.
  `estimate_template_weight()` applies its documented source-size factor for
  templates larger than 5KB.

### Changed

- Cross-package sentinels and helpers now have public names in their owning
  modules (`Undefined`, `MISSING`, coverage accessors, `STYLES`,
  `html.spaceless`, and `identity_gettext`). The previous private names still
  refer to the same objects.
- PyPI Trusted Publishing keeps ``PYTHON_GIL=0`` on free-threaded gate/build
  jobs only, never on the ``pypa/gh-action-pypi-publish`` upload job.
- `Loader`, `Filter`, and `Test` are checked when a loader is configured and when
  a filter or test is registered. A missing method, a non-callable, or a
  signature that cannot accept the value Kida passes raises `TypeError` naming
  what to change. Callables with no inspectable signature stay accepted, and
  rendering does not repeat the check. (`#373`)
- `FileSystemLoader.list_templates()` now includes `.kida` files alongside
  `.html` and `.xml`, returning recursively discovered, sorted, deduplicated
  relative POSIX paths across search paths. (`#360`)
- ``Token`` and ``TokenType`` are defined in ``kida.tokens`` and remain
  exported from ``kida``. ``kida._types`` re-exports the same objects.

### Fixed

- Preserve compiler and component-validation warning parity across bytecode-cache
  hits, including stable warning fields, ordering, Python warning categories, and
  automatic replacement of malformed or incompatible warning metadata. (`#290`)
- Streaming a `{% call %}` / `{% slot %}` component, including one imported
  from another template, now matches `render()` on `render_stream()`,
  `render_stream_async()`, and `render_block_stream_async()`. Slot callbacks
  stay string builders when the surrounding template is lowered to a
  generator. (`#305`)

### Security

- Enforce sandbox callable trust and cumulative output limits consistently across
  full, block, sync-stream, and async-stream render surfaces. Applications using
  `SandboxedEnvironment` should upgrade promptly. (`#304`)

## [0.12.0] - 2026-07-13

### Added

- Added typed literal modifiers to `{% block %}` and `{% fragment %}`
  declarations. Immutable `BlockModifierMetadata` records preserve order,
  scalar values, and source locations for framework introspection without
  changing rendering, dependency analysis, or structural block hashes. (`#268`)
- Added report-only downstream canaries for chirp-ui's HTML/component corpus
  and Milo's terminal/CLI templates. Each job proves it imports the proposed
  Kida checkout instead of the released wheel, records commit provenance, runs
  on Python 3.14t with `PYTHON_GIL=0`, uses read-only permissions, and remains
  safe for public-fork pull requests.
- Added namespaced `Extension.diagnose()` hooks to programmatic unsaved-source
  diagnosis. Hooks receive immutable source, AST, and visible component
  metadata; Kida validates ownership, confidence, current-template locations,
  and safe-edit snapshots, and isolates failures as partial `K-RUN-007`
  reports. Rendering, directory diagnosis, and CLI discovery are unchanged.
- Added snapshot-verified safe edits for strict unified closers. JSON, SARIF,
  and the public diagnostic model identify the exact `end` keyword replacement,
  while `kida.diagnostics.apply_safe_edits()` rejects stale, incomplete, or
  overlapping edits before applying anything. Advisory type, path, component,
  and migration suggestions remain non-fixing.
- Added the public `kida.diagnostics` API with immutable diagnostic facts,
  policy-neutral reports, direct diagnosis of unsaved source buffers,
  directory collection matching `kida check`, and safe conversion of Kida
  exceptions for framework adapters. The module does not expand the root
  `kida.__all__`, mutate environment registries, or add a runtime dependency.
- Added `kida check --format {text,json,sarif}` with a versioned diagnostics
  JSON v1 schema and SARIF 2.1.0 output. All three surfaces share one
  deterministic, deduplicated collection; machine output records partial scans
  and preserves the existing `0`/`1`/`2` exit policy while default text output
  and stderr routing remain compatible.
- Registered static-analysis diagnostics in the public `ErrorCode` enum,
  retaining existing `K-PRI-*`, `K-CTX-*`, and `K-ESC-*` values and adding
  stable `K-A11Y-*`, `K-TYP-*`, and `K-PATH-001` mappings. Accessibility,
  template-declaration type, and fragile-path findings expose computed `code`
  properties without changing their constructor fields or CLI behavior.
- Added K-WARN-002 detection for a Jinja `{% set %}` binding read after an
  `if` block, including nested branches, named blocks, and later reads in the
  same loop iteration. The advisory remains default-on and has no safe edit.

### Changed

- GitHub pull-request release-note collection now uses typed, fixture-tested
  Python with pagination, report-contract validation, and explicit failures for
  malformed responses or invalid ref ranges. (`#139`)
- The README and thread-safety contract now link the required Python 3.14t
  no-GIL pull-request lane and scheduled seeded debug-runtime stress evidence.
  (`#158`)
- Split the CLI monolith into private command-owned modules behind the unchanged
  `kida.cli:main` entry point. Argument parsing, lazy dispatch, execution, and
  structured presentation now have direct test seams; all eight commands keep
  their flags, help, streams, serialized shapes, and exit statuses. Focused CLI
  line/branch coverage rose from 53.7% to 94.7%, cold-start medians did not
  regress, and no dependency was added.
- Split compiler lowering, analysis, callable plans, block variants, and
  partial-evaluation tests into phase-owned modules without changing generated
  output, render surfaces, or the zero-dependency runtime.

### Fixed

- Shared `DependencyWalker`, `PurityAnalyzer`, and `BlockAnalyzer` instances
  now isolate traversal state across concurrent calls. Thread-safety docs define
  the stable-source boundary for loaders and read-only metadata mappings. (`#158`)
- K-WARN-002 now matches Jinja's block-sensitive assignment behavior: it warns
  for outer-name shadows in non-scoping `if` branches and avoids false positives
  for loop-local `for` assignments. (`#253`, `#255`)
- Live renderer updates are serialized under free-threading, and seeded no-GIL
  stress coverage now exercises shared templates, caches, registries, coverage
  instrumentation, runtime debugging, and analysis.
- Streaming error boundaries inside named blocks now preserve fallback behavior
  across the synchronous and asynchronous render surfaces.

## [0.11.0] - 2026-07-07

### Added

- Added current-version Flask, Django, and FastAPI integration guides and
  smoke-tested component examples covering full-page and fragment rendering. (`#156`)

### Changed

- Hardened GitHub release automation so releases fail before publishing when the
  worktree, main commit, tag, or curated release notes do not match. (`#134`)
- Consolidated duplicate ty checks into the report-producing `Type Check (ty)`
  CI job so pull requests run one authoritative type-check lane. (`#138`)
- Included public example tests in the standard pytest, local stability, and CI
  verification gate. (`#140`)
- Aligned local and CI Ruff gates so every tracked Python source, test, example,
  benchmark, and maintenance script is checked consistently. (`#141`)
- Split partial evaluation into phase-owned modules for constant folding,
  dead-code elimination, expression transforms, loop unrolling, component
  inlining, and temporary-node flattening without changing public behavior. (`#143`)
- Repositioned the README, package metadata, and documentation entrypoints around
  statically validated server-side components for Python. (`#155`)

### Fixed

- Corrected published installation snippets to use the PyPI distribution name,
  `kida-templates`, while retaining `kida` as the import package. (`#136`)
- Made best-effort cache, loader, README detection, terminal-width, and template
  fallback failures explicit and diagnosable while preserving graceful behavior. (`#145`)
- Fixed the public design-system example to import component definitions through
  the supported `{% from ... import ... %}` pattern and added it to CI smoke tests. (`#179`)

## [0.10.0] - 2026-05-30

### Added

- **Structured undefined diagnostics for framework debug views** — `UndefinedError.to_diagnostic()` now returns a surface-neutral payload with error code, kind, location, source snippet, ordered hints, docs URL, metadata, template stack, and component stack. The diagnostic can render escaped HTML fragments/pages or GitHub-flavored Markdown without frameworks parsing terminal-formatted exception strings.

### Fixed

- **Undefined-error source attribution survives optimized rendering paths** — F-string coalescing now preserves the template line marker used by diagnostics, so optimized templates still report the editable source line.
- **Imported component slot failures point at caller-owned source** — Errors raised inside slot bodies provided to imported components now attribute the primary diagnostic location to the caller template while retaining component-stack context.
- **Streaming runtime errors use the same template-enhanced diagnostics as full render** — Generic Python exceptions raised during `render_stream()` are wrapped with template name and line information consistently with `render()`.

## [0.9.0] - 2026-05-10

### Breaking

- **`markdown_escape` no longer escapes inline hyphens, parens, hashes, pipes, or tildes** — The autoescape table for `autoescape="markdown"` now only escapes characters that actually trigger formatting at any inline position (`\`, `` ` ``, `*`, `_`, `[`, `]`, `<`). Block-leading markers (`#`, `>`, `-`, `+`, ordered-list digits) are still escaped, but only at line start (after up to 3 spaces of indent). Output for prose, dates, version numbers, identifiers, and function-call syntax is now clean — no more `2026\-04\-24`, `K\-PAR\-001`, or `divide\(1, 0\)` in rendered markdown. **Migration**: regenerate any committed snapshot files comparing markdown-mode output (`pytest --update-snapshots` for the built-in templates). Behavior matches CommonMark/GFM parsing — characters that don't need a backslash to render correctly no longer get one.
- **`Markup` now implements `__markdown__`** — `{{ value | safe }}` (which returns `Markup`) is now honored by markdown autoescape just like HTML autoescape. Previously, `safe` was a no-op under `autoescape="markdown"` because `Markup` only implemented the `__html__` protocol. Templates that relied on the old behavior will now correctly pass safe content through unescaped.

### Added

- **Route-agnostic context contract checker** — `kida.analysis.check_context_contract()` compares template dependency paths against framework or route-provided context contracts and returns machine-readable `K-CTX-001` / `K-CTX-002` findings for missing or unused context paths.
- **Static literal attribute extraction** — `kida.analysis.extract_literal_attributes()` reports literal HTML attributes from static template text, including source locations, so frameworks can inspect IDs, targets, and data attributes without AST spelunking.
- **Static escape audit** — `kida.analysis.audit_escaping()` reports escaped output sites, disabled autoescape blocks, `| safe` uses and `reason=` text, plus trusted-markup-producing filters such as `tojson` and `xmlattr`.
- **Static privacy lint** — `kida.analysis.lint_privacy()` flags sensitive-looking context paths, secret-like literals, broad debug/context output, `| safe` on sensitive-looking values, and dynamic template names without echoing secret values.
- **Stabilized component catalog metadata** — Component metadata and `kida components --json` now include more deliberate contract fields for dependencies, source locations, call sites, and slot/default information, with public API snapshot and diagnostics coverage.
- **Report template contract manifest** — `docs/report-template-contracts.json` records built-in report templates, fixtures, snapshots, surfaces, and AMP schema mappings so template/schema drift is checked explicitly.
- **Review packet and refactor-safety examples** — New examples show multi-surface review packet rendering and refactor-safe component/template validation workflows with tests.
- **Agent steward hierarchy** — Root and scoped `AGENTS.md` files now define domain steward responsibilities across runtime, parser, compiler, analysis, render surfaces, docs, tests, schemas, examples, and workflows.

### Changed

- **Report contract hardening** — Built-in report templates now have stronger snapshot, readability, AMP schema, GitHub report, and manifest tests. Markdown table/detail/code-block rendering is covered with fixture-backed checks.
- **Large-app ergonomics analysis docs** — Advanced analysis docs now cover context contracts, component catalogs, literal attributes, escape audits, privacy linting, and review-packet inspection for framework-scale users.
- **Benchmark scripts use the project runner** — Benchmark baseline/compare scripts prefer `uv run python` and accept `PYTHON_CMD=...`, avoiding stale global pytest/plugin environments during release gates.

### Fixed

- **Built-in `release-notes` templates pass PR-body markdown through `| safe`** — `body_excerpt` and `body` fields on PRs are now marked safe in `templates/release-notes-report.md` and `templates/release-notes-detailed-report.md`, so headings (`## Summary`), bullet lists, and inline code inside PR bodies render as the PR author intended instead of as backslash-escaped literals inside `<details>` blocks.
- **Fragment render contract hardening** — Sync and async block rendering now preserve metadata and fragment/block behavior consistently across `render_block`, stream, async, and `render_with_blocks` surfaces.
- **CLI report rendering accepts list JSON roots** — `kida render` report paths now handle JSON files whose top-level value is a list, matching real CI/tool outputs.
- **Fragile-path lint no longer crashes on stale AST cache entries** — Bytecode cache metadata now avoids stale optimized-AST failures when the fragile-path lint checks templates after source changes.
- **Docs Pages build repairs** — Documentation build and release-page collateral were updated so generated docs, API pages, and health checks remain clean for the 0.9.0 release.

## [0.8.0] - 2026-04-24

### Breaking

- **`?.` and `?[...]` soften on Mapping receivers** — Optional chaining now short-circuits missing keys to `None` on any `collections.abc.Mapping` receiver (dict, `MappingProxyType`, `ChainMap`, dict subclasses), mirroring Python's `dict.get(key)` idiom and aligning with TS/Swift mental models. Object attribute misses still raise `UndefinedError` under `strict_undefined` — schema violations on objects are almost always typos. Sequence out-of-range on `?[i]` also still raises in strict mode. **Migration**: if you were relying on `?.` to raise on a missing dict key (the v0.7 behavior), drop the `?.` and use strict access `{{ user.nickname }}`, or use the `get` filter. Most code using the recommended `{{ x?.y ?? "" }}` pattern is unaffected. See `docs/tutorials/upgrade-to-v0.8.md`.

### Added

- **Relative template resolution** — `{% include %}`, `{% extends %}`, `{% embed %}`, and `{% from ... import ... %}` now accept `./` and `../` paths that resolve against the calling template's directory. Moving a folder no longer breaks every reference inside it: `{% include "./_card.html" %}` from `pages/about.html` resolves to `pages/_card.html`, and the same template works unchanged after moving `pages/` anywhere in the tree. Absolute (root-relative) names render byte-identical to before. Path-traversal protection still fires: relative resolution that walks above every loader search root raises `TemplateNotFoundError`. Direct Python callers that pass a relative name without a caller get a clear error pointing at the issue. See `docs/design/rfc-relative-template-resolution.md` for the full design; `kida.utils.template_keys.resolve_template_name()` is the new public helper. (#111)
- **Namespace aliases for template paths** — `Environment(template_aliases={...})` maps short `@name/` prefixes to root-relative subtrees so cross-cutting component libraries stop being path-coupled. With `template_aliases={"components": "ui/components", "layouts": "ui/layouts"}`, templates can write `{% include "@components/card.html" %}` or `{% extends "@layouts/base.html" %}` regardless of where the caller lives — aliases resolve before loader lookup, so the same prefix works in every cross-template statement. Aliases and `./`/`../` relative paths are orthogonal modes; aliases always resolve to an absolute root. Unknown aliases raise `TemplateNotFoundError` with the list of configured aliases. (#111)
- **`kida check --lint-fragile-paths`** — Opt-in lint rule that flags cross-template references whose target lives in the same folder as the caller (e.g. `{% include "pages/card.html" %}` from `pages/about.html`) and suggests the refactor-safe `./card.html` form. The rule covers `{% include %}`, `{% extends %}`, `{% embed %}`, `{% import %}`, and `{% from ... import %}`; references that already use `./`, `../`, or `@alias/` are ignored, and only exact same-folder matches are flagged to keep false-positives low. Default `kida check` behavior is unchanged — the rule only runs when the flag is passed. (#111)
- **Refactor-safe templates tutorial** — New `site/content/docs/tutorials/refactor-safe-templates.md` walks through the folder-move problem, when to use `./` / `../` vs `@alias/`, and a step-by-step migration recipe using `ripgrep`. Cross-linked from the tutorials index and `docs/syntax/includes.md`. (#111)
- **K-PAR-001 end-tag errors now point at `kida check`** — Orphan `{% end %}`, mismatched closing tags (e.g. `{% endfor %}` against an open `{% if %}`), and typed-end mismatches (e.g. `{% endblock %}` inside a `{% def %}`) now append a tip telling the reader to run `kida check <templates-dir> --strict` to surface every mismatch across the directory at once. New `BULK_CHECK_TIP` constant in `kida.parser.errors`, wired into the five end-tag mismatch paths across `parser/statements.py`, `parser/core.py`, and `parser/blocks/core.py`. (#112)
- **`ComponentWarning` + K-CMP-001 / K-CMP-002** — Component call validation now emits a dedicated `ComponentWarning` class and structured `K-CMP-*` error codes (`COMPONENT_CALL_SIGNATURE`, `COMPONENT_TYPE_MISMATCH`). `ComponentWarning` is exported from the top-level `kida` package. (#113)
- **`{% from ... import ... %}` call validation** — Literal `{% from "card.html" import card %}` followed by `{% call card(...) %}` now validates arguments against the imported def's metadata, not just locally-defined defs. (#113)
- **v0.7 upgrade tutorial** — New `docs/tutorials/upgrade-to-v0.7.md` collects the `strict_undefined=True` migration patterns in one page: TL;DR, the three fix patterns (`is defined`, `??`, `| default`), the `strict_undefined=False` escape hatch, and the preferred `?.` / `?[` / `| get` idioms. Cross-linked from `README.md`, the tutorials index, and the `UndefinedError` troubleshooting page.
- **v0.8 upgrade tutorial** — New `docs/tutorials/upgrade-to-v0.8.md` documents the `?.` / `?[...]` Mapping-soft semantics, the rationale, and the migration path.
- **Null-safe hint on `UndefinedError`** — When `kind="attribute/key"`, the error message now includes a second `Hint:` line pointing users at `x?.y`, `x?.y ?? ""`, and `x | get("y", '')` so they stop reaching for `.get("k", "")` under strict mode. Variable-kind errors are unchanged.
- **Docs: optional chaining surfaced in `docs/syntax/variables.md`** — Added dedicated `?.` and `?[...]` subsections under Attribute Access and Index Access.
- **`getitem_preserve_none` / `strict_getitem_preserve_none`** — New runtime helpers powering the `?[...]` Mapping-soft semantics. `?[...]` now routes through these helpers (previously emitted direct subscript); Mapping misses return `None`, Sequence out-of-range raises under strict.
- **Stability gate + `make verify-stability`** — New `docs/stability-gate.md` documents the pre-1.0 stability checklist; `make verify-stability` runs lint, format, `ty`, full pytest with coverage gate, GIL-disabled safety tests, wheel/sdist build, and a clean-venv package smoke test (`scripts/package_smoke.py`). `make verify-rc` remains an alias. (#114)
- **Public API snapshot + diagnostics contract tests** — `tests/test_public_api_snapshot.py` and `tests/test_diagnostics_contract.py` lock down the exported surface and `ErrorCode` coverage so accidental renames/removals fail loudly. (#114)
- **Core benchmark regression probes** — `benchmarks/test_benchmark_regression_core.py` and a new `scripts/benchmark_suites.sh` wrap the compile/render/stream/inherited-blocks/concurrent suites behind a single entry point with consistent regression thresholds (5% compile/render/stream, 10% concurrency). (#115, #116)

### Changed

- **Component call validation emits structured `K-CMP-*` diagnostics** — Existing call-signature and type-mismatch warnings now carry `K-CMP-001` / `K-CMP-002` error codes and are filtered as `ComponentWarning` rather than generic `UserWarning`. (#113)

### Performance

- **Compile hot-path trimmed** — Reduced per-template overhead in `compiler/core.py` and trimmed the generated async compile output; the compiler hot path is now the primary pytest-benchmark baseline. (#115)
- **Dict attribute access fast path** — `compiler/expressions.py` and `template/core.py` avoid redundant casts on Mapping attribute access. (#115)
- **Render scaffold bypass** — Render accumulator and scope management skip context-manager overhead on the fast path. (#115)
- **Sandbox output-limit cache** — `max_output_size` lookup is cached per-template rather than re-read on each render. (#115)

### Fixed

- **`from_string()` without `name=` warning now dedups per-source** — The `UserWarning` fired when a bytecode cache is configured and `from_string()` is called without `name=` previously fired on every call (~1000× per test suite for downstream libraries). It now fires once per distinct source per `Environment`, keyed by `bytecode_cache.hash_source(source)`. The first emission and warning text are unchanged, so the discoverability signal is preserved while the spam is eliminated. Two `Environment` instances warn independently; editing the template source re-arms the warning.

## [0.7.0] - 2026-04-20

### Breaking

- **`strict_undefined` now defaults to `True`** — `Environment(strict_undefined=...)` flipped from `False` (lenient) to `True` (strict) to match the documented "strict-by-default" stance. Missing variables **and** missing attribute access raise `UndefinedError` with a descriptive message (variable/attribute/key). Previously the flag was opt-in and missing attributes silently rendered as `""`, contradicting the `__init__.py` docstring. **Migration**: use `is defined`, `??` (null-coalescing), or `| default(...)` — e.g. `{% if user.nickname is defined and user.nickname %}...{% end %}`, `{{ user.nickname ?? "" }}`, or `{{ user.nickname | default("") }}`. **Escape hatch**: pass `strict_undefined=False` on the Environment to restore the prior lenient behavior (transitional shim). (#107)

### Added

- **Parser error hints for Jinja2 traps** — When a template uses a Jinja2-only block keyword that Kida does not accept, the `K-PAR-001` ParseError now prepends a targeted suggestion before the generic "Valid keywords: …" list. Covers `macro` → `{% def %}`, `endmacro`/`endset` → unified `{% end %}`, `namespace` → `{% let %}`/`{% export %}`, and `fill`/`endfill` → `{% slot %}` inside `{% call %}`. The trap table lives in `kida.parser.errors.JINJA2_TRAPS` and is data-only — easy to extend as new traps surface. (#106)
- **RenderCapture** — Block-level capture, search indexing, and freeze cache. (#99)
- **Reject non-top-level `{% def %}` / `{% region %}`** — Definitions outside the top level now fail fast at parse time with a retargeted Undefined hint. (#100)
- **Python 3.14+ idioms** — Adopt `TypedDict`, `match/case`, and `__slots__` across the codebase. (#98)
- **Render-surface parity corpus & sandbox fuzz** — HTML / terminal / markdown parity corpus, fragment scaffolding, and sandbox fuzz harness for leaf-node hardening. (#103)
- **`AGENTS.md`** — Contributor safety/values guide for agents working in this repo. (#104)

### Fixed

- **Docs: `{% macro %}` false claim corrected** — `CLAUDE.md`, `docs/syntax/_index.md`, `docs/syntax/functions.md`, `docs/tutorials/migrate-from-jinja2.md`, `.cursor/skills/kida-jinja2-migration/SKILL.md`, and `releases/0.1.0.md` previously implied `{% macro %}` was a valid Kida keyword. It is not (attempts raise `K-PAR-001: Unknown block keyword: macro`). Docs now clearly state that `{% macro %}` must be renamed to `{% def %}` when migrating from Jinja2. (#106)
- **CoercionWarning coverage** — Warning now extends to collection/number filters; lint gates added to prevent regressions. (#97)
- **PrecedenceWarning — parenthesized nullish fallback** — Warning no longer fires when the nullish fallback is explicitly parenthesized. (#96)
- **GitHub Action default Python version** — Bumped from 3.12 to 3.14 to match project support. (#94)
- **Leaf-node hardening** — Bug fixes, dead-code removal, and test-gap closure across parser/compiler leaf nodes. (#105)

### Changed

- **`jinja2_compat_warnings` defaults to `True`** — `MigrationWarning` (K-WARN-002) now fires out of the box on the canonical Jinja2 `{% set %}` scoping trap (nested `{% set x %}` shadowing an outer `{% let x %}` or `{% export x %}`). The warning was previously silent unless users opted in. The trigger is **narrowly scoped** to the actual trap pattern — fresh names used for legitimate block-scoped work (e.g., loop-local counters) do not warn. Suppress via `Environment(jinja2_compat_warnings=False)` or `warnings.filterwarnings("ignore", category=MigrationWarning)`. Warning message now names the shadowed variable and the shadowing source (`{% let %}` or `{% export %}`) for actionable diagnostics. (#106)

## [0.6.0] - 2026-04-13

### Added

- **Component framework** — Def introspection API (`DefMetadata`, `DefParamInfo`, `list_defs`, `def_metadata`), component call stack in error reporting, `kida components` CLI command, type-aware prop validation with `TypeMismatch` diagnostics, Components Guide and Jinja2-vs-Kida comparison docs. (#90)
- **`kida readme` CLI** — Auto-generates README.md from project metadata (pyproject.toml, filesystem, git). Ships 4 preset templates (default, minimal, library, cli) with `--set` overrides and `--json` debug mode. (#89)

### Fixed

- **Sandbox `max_output_size` enforcement** — Was declared but never checked; now enforced. (#91)
- **Block capture rejection** — `{% set x %}...{% endset %}` block capture rejected at parse time. (#91)
- **Error codes for all SecurityError raises** — K-SEC-001 through K-SEC-005. (#91)
- **Autoescape validation at construction** — Invalid autoescape mode now rejected at `Environment()` creation, not first compile. (#91)
- **Structured errors** — All bare `RuntimeError` raises replaced with `TemplateRuntimeError`. (#91)
- **Optional chaining display** — `?.` now renders `""` instead of `"None"` in display context. (#91)
- **Broken `except` clauses** — Fixed 32 `except X, Y:` clauses (Python 2 syntax that only catches the first type). (#92)
- **`render_with_blocks()` validation** — Unknown block names now raise with did-you-mean suggestions. (#92)
- **Unknown compiler node types** — Now raises instead of silently ignoring. (#92)
- **CLI check error reporting** — Errors no longer swallowed silently. (#92)
- **`_Undefined.get()` API** — Fixed to match expected semantics. (#92)

### Changed

- **New warnings** — `PrecedenceWarning` (K-WARN-001) for `?? + |` without parens, `CoercionWarning` for silent filter type coercion, `MigrationWarning` (K-WARN-002) for `set` scoping with `jinja2_compat_warnings` flag. (#91)
- **`strict_undefined` mode** — Opt-in `Environment(strict_undefined=True)` for catching attribute typos. (#92)
- **`UndefinedError` context** — Attribute/key lookups now say "Undefined attribute/key" instead of "Undefined variable". (#92)
- **ErrorCode coverage** — Pushed from 21 to 73+ raise sites with full docs for all 38 ErrorCode values. (#91)

## [0.5.0] - 2026-04-12

### Added

- **`tojson` attribute mode** — `{{ value | tojson(attr=true) }}` HTML-entity-encodes JSON for safe use in double-quoted HTML attributes (e.g. Alpine `x-data`). Default `tojson` behavior is unchanged for `<script>` tags and JSON-in-script contexts.
- **`plain()` t-string tag** — New `plain(t"...")` tag for t-string inline templates that renders without HTML escaping.
- **Kida × Milo integration** — Saga benchmarks, terminal tutorial, and vision rewrite for the Milo integration layer.
- **GitHub App token support** — Branded PR comments now support GitHub App tokens for authentication. (#83)

### Fixed

- **Partial evaluator preserves loop var bindings** — Unrolled `for`-loops no longer lose loop variable bindings when the partial evaluator inlines the loop body. (#78, #79)

### Changed

- **Performance** — Cache `str.join` as local variable and enable built-in pure filter folding for faster template compilation. (#80)
- **Dispatch-dict compiler refactor** — Expression compilation in `_compile_expr` now uses a dispatch dictionary instead of if/elif chains. (#87)
- **Documentation audit** — Comprehensive accuracy, IA, and completeness pass across all docs. (#86)
- **CI dependency bumps** — Updated `actions/upload-artifact` to v7, `actions/setup-python` to v6, and `actions/download-artifact` to v8.

## [0.4.1] - 2026-04-10

### Fixed

- Partial evaluator now folds all types from `static_context`, including dicts, lists, and custom objects. Non-constant-safe types that Python's `compile()` rejects in `ast.Constant` nodes are emitted as precomputed module-level bindings (`_pc_N`), injected into the exec namespace at template load time. (`#68`)
- Scoped slot `let:` bindings now work correctly when the binding variable is referenced more than once in the slot body. The CSE (common subexpression elimination) optimisation previously hoisted the variable lookup to function entry — before `_slot_kwargs` were pushed onto the scope stack — causing `UndefinedError`. Slot bodies are now excluded from eager caching. (`#70`)

## [0.4.0] - 2026-04-10

### Added

- **List comprehensions** — `[expr for var in iterable if condition]` in template expressions with full parser, compiler, dependency tracking, and purity analysis integration. (#62)
- **Error boundaries** — `{% try %}...{% fallback %}...{% end %}` catches rendering errors and substitutes fallback content without aborting the page. Supports error binding, nesting, and streaming. (#61)
- **Scoped slots** — `{% slot let:name=expr %}` exposes data from components back to callers via `let:` bindings on `{% call %}`. (#61)
- **`{% trans %}` / `{% pluralize %}` blocks** — Internationalization with variable interpolation, plural forms, and automatic escaping. (#61)
- **Babel message extraction** — `kida.babel.extract` entry point for `pybabel extract` compatibility. (#63)
- **`kida i18n` CLI** — `kida i18n extract` and `kida i18n analyze` commands for standalone message extraction and translation coverage analysis. (#63)
- **i18n analysis module** — Tracks translatable strings, detects missing translations, integrates with dependency and purity analyzers. (#63)
- **Partial evaluator phase 1** — Constant folding, filter inlining for pure built-in filters, assignment propagation, static loop unrolling, literal evaluation, and boolean short-circuit simplification. Opt-in via `Environment(partial_eval=True)`. (#64)
- **Partial evaluator phase 2** — Extends optimization to conditional expressions, nested structures, string operations, comprehension folding, and cross-block constant propagation. (#65)
- **`kida compile --optimize` CLI** — Inspect the optimized AST with before/after comparisons. (#64, #65)
- **`@pure` decorator** — Mark custom filters for compile-time evaluation when inputs are static. (#64)

### Changed

- **Performance docs** — Updated to cover partial evaluation strategies and benchmarks.
- **Compiler docs** — New sections on the optimization pipeline and `@pure` decorator.
- **Configuration docs** — Documents `partial_eval` and related environment options.
- **Custom filters docs** — Added `@pure` decorator usage and compile-time evaluation guide.

## [0.3.4] - 2026-04-09

### Added

- **`provide`/`consume` render context** — `{% provide key = expr %}` / `consume("key")` primitive for parent-to-child component state flow across slot boundaries. Stack-based nesting with `try/finally` cleanup.
- **Agentic comment templates** — GitHub Action now supports agentic comment templates with release notes rendering across multiple surfaces.
- **Release notes action** — Multi-surface rendering and rich data collection for automated release notes generation.
- **AMP protocol documentation** — Agent template site documentation for the AMP protocol.

### Fixed

- **Markup-aware `~` operator** — `code(x) ~ " " ~ copy_button(x)` no longer double-escapes HTML. Also fixes the `+` operator's string concatenation branch.
- **GitHub Action description** — Shortened `action.yml` description to meet GitHub's 125-character limit.

### Changed

- **README** — Slimmed down README, promoted Render Anywhere as hero section.

## [0.3.3] - 2026-04-07

### Added

- **`syntax()` terminal filter** — Regex-based JSON and YAML syntax highlighting for terminal rendering mode.
- **PR comment support in GitHub Action** — CI reports can now be posted as pull request comments in addition to step summaries. Includes comment deduplication via `comment-header`, `comment-mode: append` for combining multiple reports into one comment, and extra template variables via the `context` input.

### Fixed

- **`CachedBlocksDict` miss tracking** — Fixed cache miss tracking so block lookups that miss are properly recorded; expanded test coverage for cached blocks, purity checks, and t-strings.

## [0.3.2] - 2026-04-03

### Added

- **`kida explain` CLI** — `kida explain <template>` prints which compile-time optimizations are active (f-string coalescing, dead code elimination, partial evaluation, component inlining, free-threading status).
- **`kida bench` CLI** — Quick benchmarking command for template compile and render performance.
- **Expanded partial evaluator** — Handles `Def`, `FuncCall`, `MarkSafe`, `NullCoalesce`, `OptionalFilter`, `SafePipeline`, `Slot`, and `SlotBlock` nodes for deeper compile-time optimization.
- **Partial eval benchmarks** — Dedicated benchmark suite for measuring partial evaluation speedups.
- **Terminal benchmarks** — Dedicated benchmark suite for terminal rendering mode.
- **Kida vs Jinja2 comparison** — Side-by-side comparison document covering syntax, architecture, performance, and feature differences.

### Changed

- **Python 3.14 modernization** — `@final` decorators on key classes; `match` statements replace `if`/`elif` chains throughout the partial evaluator and constant evaluator; stricter ruff linting rules.
- **Consolidated AST traversals** — Dependency analysis merged redundant walks into a single-pass visitor, reducing compile-time overhead.
- **Cached AST in bytecode cache** — Bytecode cache now stores parsed AST alongside compiled code for faster recompilation.
- **Render helper consolidation** — Deduplicated common patterns in `render_helpers.py` and `render_context.py`.
- **README rewrite** — Concise, feature-focused README with architecture overview and benchmark highlights.
- **Import path cleanup** — `TemplateSyntaxError` imported from `kida.exceptions` instead of `kida.environment.exceptions`.

### Removed

- **`analysis/visitor.py`** — Redundant visitor module consolidated into `analysis/node_visitor.py`.

## [0.3.1] - 2026-04-02

### Added

- **Safe pipeline (`?|>`)** — None-propagating filter chain. If the value is None, all subsequent filters are skipped instead of erroring: `{{ user?.name ?|> upper ?|> trim ?? "Anonymous" }}`.
- **Optional filter (`?|`)** — Skip a single filter when the value is None: `{{ value ?| upper ?? "N/A" }}`. Unlike `| default("") | filter`, preserves falsy values like `0` and `""`.
- **Nullish assignment (`??=`)** — Assign only if the variable is undefined or None. Works with `let`, `set`, `export`, and `promote`: `{% let title ??= "Untitled" %}`.
- **`promote` keyword** — Alias for `export`. Reads more naturally for scope promotion: `{% promote result = value %}`.
- **Markdown rendering mode** — `autoescape="markdown"` with markdown-safe escaping and CI report filters.
- **GitHub Action** — `lbliii/kida@v0.3.1` renders CI reports (pytest, coverage, ruff, ty, jest, gotest, SARIF) as step summaries or PR comments.
- **SARIF parser** — Parse SARIF static analysis output for template rendering.
- **LCOV parser** — Parse LCOV coverage data for template rendering.
- **JUnit XML parser** — Parse JUnit XML test results for template rendering.
- **Built-in CI report templates** — `pytest`, `coverage`, `ruff`, `ty`, `jest`, `gotest`, `sarif` templates with snapshot tests.

### Changed

- **Jinja2 migration docs** — Documented sharp edges and behavioral differences for migrators.
- **Benchmark regression gate** — Excluded Jinja2 tests from benchmark regression checks (CI noise).

## [0.3.0] - 2026-03-26

### Added

- **Terminal rendering mode** — `Environment(autoescape="terminal")` activates declarative terminal/CLI output. Includes ANSI-safe escaping, 30+ terminal filters (colors, badges, tables, trees, diffs), icon/box-drawing character sets with Unicode/ASCII degradation, reusable built-in components (panel, header, footer, rule, connector, row, cols), and TTY/NO_COLOR-aware graceful fallbacks.
- **S-tier terminal enhancements** — Configurable character width (`WidthStrategy`) with terminal probe auto-detection and wcwidth support; VS15 text presentation selectors; `fg()`/`bg()` color depth fallback (truecolor → 256 → basic → none); `LiveRenderer` for in-place terminal re-rendering with `Spinner` animation; `stream_to_terminal()` for progressive chunk-by-chunk output; responsive `stack()` component (side-by-side when wide, stacked when narrow).
- **`kida render` CLI** — `kida render template.txt --data context.json [--stream]` for rendering templates from the command line.
- **Framework integrations** — `kida.contrib.flask`, `kida.contrib.starlette`, and `kida.contrib.django` adapter modules for Flask, Starlette/FastAPI, and Django.
- **`SandboxedEnvironment`** — Configurable security policies with read-only collection method restrictions, call-time safety checking, and `allow_mutating_methods` / `allow_calling` allowlists.
- **Template coverage collector** — `CoverageCollector` tracks which template lines execute during rendering, with LCOV and Cobertura output formats.
- **Accessibility linting** — `a11y.py` checks for `img-alt`, `heading-order`, `html-lang`, and `input-label` violations.
- **Template type checker** — `{% template %}` declarations for annotating expected context types with compile-time validation.
- **Template formatter** — `kida fmt` opinionated template formatter with configurable blank line and indentation rules.
- **Extension/plugin architecture** — `Extension` base class with `node_types` registration, `_extension_compilers` dispatch, and `_extension_end_keywords` for custom tags.
- **Content stacks/portals** — `{% push %}` / `{% stack %}` tags for collecting and rendering content from nested templates (CSS/JS aggregation).
- **CSP nonce support** — `inject_csp_nonce()` and `csp_nonce_filter` for inline script/style Content Security Policy compliance.
- **`StreamTransform`** — Progressive rendering transform for streaming template output.
- **Unified `NodeVisitor`/`NodeTransformer`** — MRO-aware dispatch cache for AST traversal.
- **Terminal examples** — 8 new examples: `terminal_basic`, `terminal_dashboard`, `terminal_table`, `terminal_deploy`, `terminal_gitlog`, `terminal_layout`, `terminal_live`, `terminal_monitor`, `terminal_render`, `terminal_report`.

### Changed

- **Immutable AST** — Frozen-dataclass AST nodes with structural equality.
- **Free-threading safe `RenderContext`** — No shared mutable state; `__setattr__` override removed from hot path (was causing 22–49% benchmark regression).
- **Custom exception hierarchy** — `kida.exceptions` module with source-context-aware error classes, extracted from `environment.exceptions`.
- **Constant folding** — Compiler partial evaluator folds constant expressions at compile time.
- **Output coalescing** — Adjacent string concatenations merged in compiled output.
- **Compiler pipeline optimizations** — Copy-on-write AST transformer replaces `deepcopy` in `sync_body_to_stream`; class-level dispatch table hoisted from per-instance bound methods; `_block_has_append_rebind` flag replaces post-hoc `ast.walk` scans.
- **Parser validation** — Raises `ParseError` on multiple `{% template %}` declarations.
- **Extension compiler dispatch** — `_extension_compilers` dict lookup replaces try/except iteration.

## [0.2.9] - 2026-03-23

### Added

- **`kida check` CLI** — `kida check <dir>` loads and parses every `*.html` template under a directory (syntax plus loader resolution). Optional `--strict` flags unified `{% end %}` closers with suggestions for explicit `{% endblock %}`, `{% enddef %}`, etc. Optional `--validate-calls` checks macro call sites against defs via `BlockAnalyzer` (unknown params, missing required, duplicates).
- **Parser unified-end tracking** — Parser records unified `{% end %}` closures for strict-mode diagnostics.

### Changed

- **`render_block()` ancestor macro imports** — Block-only renders resolve macro imports from ancestor templates consistently with full-template loads.
- **Globals setup** — Reuses the cached inheritance chain instead of rebuilding it.
- **Compiler traversal reductions** — Fewer redundant AST walks during f-string coalescing and post-compile validation; consolidated `saved_blocks` iteration; `_analyze_for_cse` deduplicates CSE analysis call sites.
- **Benchmark matrix** — `benchmarks/RESULTS.md` refreshed for Python 3.14t free-threading.

### Documentation

- End-tag guidance for unified `{% end %}` versus explicit block closers.

## [0.2.8] - 2026-03-18

### Added

- **`{% yield %}` directive** — Context-independent slot rendering for nested `{% def %}` / `{% call %}` chains. `{% yield %}` renders the caller's default slot; `{% yield name %}` renders a named slot. Replaces the fragile `{% slot x %}{% slot x %}{% end %}` double-nesting workaround with clear, unambiguous syntax.
- **Region default expressions** — Optional region parameters now support arbitrary expressions as defaults (e.g. `meta=page.metadata`, `count=items | length`, `title=page?.title ?? "Default"`). Previously only simple variable names worked; complex expressions leaked an internal sentinel. Defaults are evaluated at call time from the caller's context. Static analysis (`depends_on`) correctly captures paths from complex defaults.
- **Region `_blocks` parameter** — Region callables now receive the block dispatch dict, enabling regions to render inherited blocks within `render_block()` flows.
- **Imported macro namespace injection** — `MacroWrapper` now injects the defining template's namespace so imported macros can call sibling macros (e.g. `article_card` calling `tag_list` from the same import) without the caller importing every dependency.
- **Regions example** — New `examples/regions/` with a working app, templates, and test suite demonstrating parameterized region blocks.

### Changed

- **mtime-based `auto_reload` stale checks** — `get_template()` now checks file mtime (`st_mtime_ns`) before reading and hashing source. Skips the slow hash-comparison path when the file hasn't been modified, reducing per-call overhead for `auto_reload=True` environments.
- **Pre-computed block wrappers** — `CachedBlocksDict` builds wrapper functions once at init instead of creating a new closure on every `.get()`, `.setdefault()`, or `[]` access.
- **Single-pass context merge** — `_build_render_context` uses `{**globals, **args, **kwargs}` dict unpacking instead of filtering `UNDEFINED` values and calling `.update()` multiple times.
- **`lookup_scope` fast path** — Skips the `reversed()` iterator when `scope_stack` is empty (the common case at template top level).
- **Single-pass tag counting** — `estimate_template_weight` scans template source once instead of four separate `str.count()` calls.
- **Compiler node dispatch table** — Built once at `__init__` instead of being reconstructed per compilation pass.

## [0.2.7] - 2026-03-12

### Added

- **`typeof` filter** — Returns stable type names for common template values: `bool`, `int`, `float`, `path`, `list`, `dict`, `none`, and `str`. Useful for debugging mixed YAML/config inputs in templates.
- **Macro collision diagnostics** — Imported macros now raise a targeted error when used as iterables, helping diagnose macro/context variable name collisions like `route_tabs` vs `render_route_tabs`.

### Changed

- **Template error handling improvements** — `pluralize` now raises on non-numeric input; `replace` coerces `count` from YAML/config strings and raises on invalid coercion; `decimal` and `format_number` support `strict=True`; runtime error enhancement adds clearer suggestions for macro iteration, date/strftime, invalid numeric literals, and sequence-only filters.
- **`join` and `reverse` filters (breaking)** — No longer fall back to `str(value)` or `str(value)[::-1]` on non-iterable input. `42 | join(", ")` and `42 | reverse` now raise `TypeError` instead of returning `"42"` or `"24"`. Use `list(value) | reverse` or ensure iterable input for `join`.

### Fixed

- **Nested slot passthrough** — Empty or whitespace-only slot bodies now delegate correctly to the outer caller in nested `{% def %}` / `{% call %}` / `{% slot %}` chains, fixing layout/component passthrough patterns.

## [0.2.6] - 2026-03-09

### Added

- **`{% region %}` blocks** — Parameterized blocks that work as both blocks (for `render_block()`) and callables (for `{{ name(args) }}`). Use when you need parameterized fragments for HTMX partials, OOB updates, or layout composition. Regions support required and optional params, default values, and access to outer render context.
- **Region metadata** — `BlockMetadata` now includes `is_region` and `region_params`. `TemplateMetadata.regions()` returns only region-typed blocks for framework OOB discovery (e.g. Chirp's AST-driven layout contracts).
- **Functions reference docs** — New syntax page documenting `{% def %}`, `{% region %}`, parameters, typed params, slots, `caller()`, `has_slot()`, and the regions vs defs comparison.
- **render_block and def scope troubleshooting** — New guide explaining the historical limitation where blocks could not inherit defs from the same template, how 0.2.6 lets blocks call top-level defs, and when to still split defs into imports or use regions for shared logic.
- **Framework integration docs** — Expanded guide with Chirp + Regions step-by-step, adapter pattern, and case studies for Bengal, Chirp, and Dori.
- **Doc tracks** — Learning tracks for Chirp+Kida, framework integration, and Jinja2 migration.
- **Render block tests** — Test suite for `render_block()` contract (Chirp fragment dependency), inheritance, regions, and slot context inheritance.

### Changed

- **Top-level defs and regions in globals setup** — Defs and regions at template top-level are now compiled into `_globals_setup`, so `render_block()` has access to macros and region callables. Fixes `NameError` when blocks call defs defined in the same template.
- **Compiler preamble refactor** — `_make_runtime_preamble()` centralizes shared runtime locals (scope stack, escape/str, buf/append, acc). `_make_block_preamble()` and `_make_render_preamble()` delegate to it.
- **Block/region name collision** — Compiler rejects duplicate block and region names with `TemplateSyntaxError`.

### Fixed

- **render_block def scope** — Blocks can now call defs from the same template when defs are top-level; previously `render_block("content")` would fail with `NameError` if the block used `{{ helper() }}` and `helper` was a def in the same file.

## [0.2.5] - 2026-03-07

### Added

- **Filter modularization** — Built-in filters split into category submodules (`_collections`, `_debug`, `_html_security`, `_misc`, `_numbers`, `_string`, `_type_conversion`, `_validation`). `_impl.py` is now a registry aggregating implementations. Improves maintainability and discoverability.
- **Tests reference docs** — New reference page documenting all built-in tests (`defined`, `undefined`, `string`, `number`, `mapping`, `iterable`, comparison tests, HTMX tests, etc.).
- **Configuration reference docs** — Expanded documentation for all `Environment` options (loader, autoescape, bytecode_cache, etc.).
- **Benchmark dimensions** — New benchmark suites: static_context vs dynamic render, bytecode cache disk load, introspection (template_metadata, list_blocks, get_template_structure, render_block). `benchmark_compare.sh` integrated into release gate.
- **Render output regression guards** — Test suite for non-empty render, loop count parity, include chain counts, inheritance block deduplication, stream vs render parity. Run as release regression gate before PyPI publish.
- **PyPI publish workflow** — `.github/workflows/python-publish.yml` triggers on release publish; runs regression gate (expression tests, output guards, benchmark compare) before building and uploading to PyPI.

### Changed

- **`render_block()` performance** — Lock removed from cache-hit path in `_effective_block_map` and `_inheritance_chain`. Cache-hit path reads without lock; double-check inside lock on miss. ~2µs per call improvement.
- **Polymorphic `+` operator** — `add_polymorphic()` now preserves Python semantics for compatible types (`list + list`, `tuple + tuple`). Avoids silently stringifying collection arithmetic, which could explode template output. String concatenation fallback still applies when one operand is string-like.
- **Template inheritance refactor** — `TemplateInheritanceMixin` extracted to `template/inheritance.py` with cached inheritance chain and effective block maps. `_build_local_block_maps()` precomputes block function maps at load time.
- **Error enhancement extraction** — `enhance_template_error()` moved to pure function in `template/error_enhancement.py`. Converts generic exceptions to `TemplateRuntimeError` with template name, line, and source snippet. Handles `NoneComparisonError` specially.
- **Attribute helpers extraction** — `safe_getattr()` and `getattr_preserve_none()` moved from `Template` to `template/helpers.py` for reuse. `html_escape` passed via render helpers instead of instance method.

### Fixed

- **Inherited block benchmark regression** — Lock acquisition on cache-hit path was adding ~2µs per `render_block()` call; fixed by lock-free read path with double-check on miss.

## [0.2.4] - 2026-03-06

### Added

- **Composition API** — `kida.composition` module with `validate_block_exists()`, `validate_template_block()`, and `get_structure()` for frameworks (Chirp, Dori) that compose templates via block rendering. `TemplateStructureManifest` exposes block names, extends parent, and dependencies.
- **Inherited block support** — `render_block()` and `list_blocks()` now include blocks inherited from parent templates. Child templates can render parent-only blocks (e.g. `render_block("sidebar")` on a descendant).
- **Slot context inheritance** — Lexical caller scoping for nested `{% def %}` / `{% call %}` / `{% slot %}` chains. `caller()` in slot bodies inside defs now correctly resolves to the def's caller, enabling layout chains (Dori/chirpui).
- **String concatenation** — Polymorphic `+` operator: numeric add when both operands are numeric, otherwise string concatenation. `{{ "Hello" + " " + name }}` and `{{ 1 + 2 }}` both work as expected.
- **String escape decoding** — Lexer decodes Python-style escape sequences in string literals: `\n`, `\t`, `\r`, `\\`, `\'`, `\"`, `\uXXXX`, `\UXXXXXXXX`.
- **Parser error codes** — `ParseError` now carries `ErrorCode` (e.g. `UNEXPECTED_TOKEN`, `UNCLOSED_BLOCK`, `INVALID_IDENTIFIER`) with docs URLs. `TokenType.display_name` provides human-readable names for error messages.
- **Block/fragment hyphen detection** — Parser rejects `{% block foo-bar %}` and `{% fragment foo-bar %}` with a suggestion to use underscores.
- **Framework integration docs** — New guide for block rendering, introspection, and composition APIs (Chirp, Bengal, Dori).
- **`strip_colors` export** — Restored colored exception output; `strip_colors()` available from `kida` for log-friendly output.

### Changed

- **Async API contract clarified** — `Template.render_async()` is now explicitly a thread-pool wrapper for synchronous templates. Async templates should use `render_stream_async()`.
- **Fragment cache TTL semantics** — `{% cache key, ttl=... %}` now enforces per-fragment TTL overrides (supports numeric seconds and `s/m/h/d` duration suffixes).

### Fixed

- **Bytecode cache write race** — `BytecodeCache.set()` now uses unique temp files plus atomic `os.replace()`, preventing concurrent writer collisions on shared `.tmp` paths.

## [0.2.3] - 2026-03-03

### Added

- **`{% flush %}` directive** — Emits a streaming boundary so buffered output is yielded immediately. Use for chunked HTTP and SSE to control when data reaches the client.
- **Resource exhaustion guards** — `max_extends_depth` (50) limits inheritance chains; partial evaluator depth limit (100) prevents stack overflow on deep attribute chains; `MAX_FILTER_CHAIN_LEN` (200) caps filter/pipeline length. Circular inheritance detection raises `TemplateRuntimeError`.
- **Encoding edge case tests** — BOM, NUL bytes, surrogates, invalid UTF-8, Latin-1 in template source and `FileSystemLoader`.
- **Concurrency tests** — BytecodeCache get/set, mixed `render()`/`render_stream()` on same template.
- **Property tests** — Parser and E2E Hypothesis fuzz; never crashes on arbitrary input.
- **Scaling benchmarks** — Inheritance depth, filter chains, `add_filter` vs `update_filters`, partial eval, template cache contention. See `benchmarks/RESULTS.md` for Kida vs Jinja2 matrix.
- **Coverage threshold** — `fail_under=80` in pyproject.toml.
- **Hypothesis CI profile** — `max_examples=200` when `CI=true`.
- **Def/slot name validation** — Compiler validates `{% def %}` and `{% slot %}` names with identifier regex; rejects invalid names at compile time.

### Changed

- **Thread-safety CI** — Now runs `test_bytecode_cache_concurrency.py` in addition to stress and LRU tests.
- **UNDEFINED in globals** — Render context filters `UNDEFINED` from `env.globals` before macro imports; prevents accidental exposure to templates. Documented in `custom-globals.md`.
- **Error attribution** — Improved source mapping and DX for template errors.

### Fixed

- **K-RUN-007** — Isolate `import_stack` and exclude `UNDEFINED` in macro imports; fixes shared mutable state in concurrent rendering.

### Security

- **Path traversal** — `BytecodeCache` rejects template names containing path traversal (`..`, path separators). `PackageLoader.get_source` rejects path traversal in template names.

## [0.2.2] - 2026-02-18

### Added

- **Named slots in `{% call %}` blocks** — `{% call %}` now supports per-slot
  content blocks with `{% slot name %}...{% end %}`, mapped to matching
  placeholders in `{% def %}`. Default-slot behavior remains backward-compatible.

### Changed

- **`caller()` slot dispatch** — call wrappers now support both `caller()` for the
  default slot and `caller("slot_name")` for named slot content, enabling
  multi-region component APIs.

- **Slot-aware analysis and transforms** — static analysis visitors and partial
  evaluation now traverse slot bodies inside `CallBlock`, so slot-contained calls
  and expressions are included in validation and optimization passes.

### Fixed

- **Circular macro import detection (`K-TPL-003`)** — `{% from "x" import y %}`
  now detects direct and transitive self-import cycles and raises
  `TemplateRuntimeError` with a deterministic error code instead of recursing
  until failure.

## [0.2.1] - 2026-02-14

### Added

- **Dead code elimination** — Const-only pass removes branches whose conditions are
  provably constant (e.g. `{% if false %}...{% end %}`, `{% if 1+1==2 %}...{% end %}`).
  Runs without `static_context`. Skips inlining when the body contains block-scoped nodes
  (Set, Let, Capture, Export) to preserve scoping semantics.

- **Filter/Pipeline partial evaluation** — When `static_context` is provided, the
  partial evaluator now evaluates Filter and Pipeline nodes for pure filters
  (e.g. `{{ site.title | default("Home") }}`, `{{ site.title | upper }}`). Uses
  built-in pure filters plus `Environment.pure_filters`.

## [0.2.0] - 2026-02-13

### Added

- **Streaming rendering** — `template.render_stream(**ctx)` yields template output as string chunks via Python generators. The compiler generates both StringBuilder (`render()`) and generator (`render_stream()`) functions from each template in a single compilation pass. Supports full template inheritance (`{% extends %}`, `{% block %}`), includes, and all control flow. Buffering blocks (`{% capture %}`, `{% spaceless %}`, `{% cache %}`, `{% filter %}`) buffer internally and yield the processed result. No performance impact on `render()` — the existing StringBuilder path is unchanged.

- **Native async streaming** — `template.render_stream_async(**ctx)` yields template output as string chunks via async generators. Supports native `{% async for %}` loops over async iterables, `{{ await expr }}` for inline coroutine resolution, and `{% empty %}` fallback clauses. All templates generate async streaming variants, enabling async child templates to extend sync parents seamlessly.

- **`AsyncLoopContext`** — Loop variable (`loop`) for `{% async for %}`. Provides index-forward properties (`index`, `index0`, `first`, `previtem`, `cycle()`). Size-dependent properties (`last`, `length`, `revindex`) raise `TemplateRuntimeError` since async iterables have no known length.

- **`render_block_stream_async(block_name, **ctx)`** — Render a single block as an async stream. Falls back to wrapping the sync block stream when no async variant exists.

- **`RenderedTemplate`** — Lazy iterable wrapper around `render_stream()`. Construct with a template and context dict, iterate to get chunks on demand.

  ```python
  from kida import RenderedTemplate

  rendered = RenderedTemplate(template, {"items": data})
  for chunk in rendered:
      send_to_client(chunk)
  ```

- **`Template.is_async`** — Boolean property indicating whether a template contains `{% async for %}` or `{{ await }}` constructs. `render()` and `render_stream()` raise `TemplateRuntimeError` when called on async templates.

- **`async_render_context()`** — Async context manager for per-render state isolation, matching the sync `render_context()` API.

- **Compiler-emitted profiling instrumentation** — `profiled_render()` now automatically tracks blocks (with timing), filters (call counts), and macros (call counts) without manual instrumentation. The compiler emits `_acc = _get_accumulator()` once per function and gates all recording behind a falsy check, so zero overhead when profiling is disabled.

- **Include scope propagation** — Loop variables from `{% for %}` and block-scoped `{% set %}` variables are now visible inside `{% include %}` templates. The compiler merges scope-stack and loop locals into a context copy at include call sites.

- **Bytecode cache warning** — `from_string()` without `name=` now emits a `UserWarning` when a `bytecode_cache` is configured, explaining how to enable caching.

- **ChoiceLoader** — Try multiple loaders in order, returning the first match. Enables theme fallback patterns where a custom theme overrides a subset of templates and the default theme provides the rest.

- **PrefixLoader** — Namespace templates by prefix, delegating to per-prefix loaders. Enables plugin architectures where different template sources are isolated by namespace.

- **PackageLoader** — Load templates from installed Python packages via `importlib.resources`. Enables pip-installable themes, plugins, and framework default templates without path resolution.

- **FunctionLoader** — Wrap any callable as a template loader. Returns `str`, `(str, filename)`, or `None`. Simplest way to create a custom loading strategy.

- **Static analysis API** — `validate_context()` for pre-render variable checking, plus `AnalysisConfig`, `BlockMetadata`, and `TemplateMetadata` exposed as lazy-loaded public surface from `kida`.

- **`*args` and `**kwargs` support in `{% def %}`** — Template-defined functions now accept variadic positional and keyword arguments.

- **Better error messages** — `UndefinedError` now suggests similar variable names via fuzzy matching. `TemplateSyntaxError` includes source snippets with line context. `DictLoader` suggests similar template names on miss. Bare `RuntimeError`s include template name and line context.

- **Typed `{% def %}` parameters** — Function parameters now accept optional type annotations
  following Python syntax: `{% def card(title: str, items: list, style: str | None = none) %}`.
  Annotations support simple types, unions (`str | None`), and generics (`dict[str, int]`).
  A new `DefParam` AST node carries name and annotation. The compiler propagates annotations
  into generated Python AST for IDE support. Enable `validate_calls=True` on the Environment
  to get compile-time warnings for unknown params, missing required args, and other call-site
  mismatches. Backward-compatible — the `Def.args` property still returns parameter names.

- **`_Undefined` sentinel** — Missing attribute access now returns an `_Undefined` sentinel
  instead of an empty string. `_Undefined` is falsy, stringifies to `""`, and is iterable
  (yields nothing), so existing templates are unaffected. The key improvement: `is defined`
  and `is undefined` tests now work correctly on attribute chains
  (e.g. `{% if pokemon.name is defined %}`).

- **Conditional blocks** — `{% block name if condition %}` skips the block body when the
  condition is falsy. Works with template inheritance — child blocks can override both
  content and condition.

- **`classes` filter** — Joins a list of CSS class names, dropping falsy values. Flattens
  nested lists. Ideal for conditional class composition:
  `{{ ["btn", "active" if is_active, ""] | classes }}` → `btn active`.

- **`decimal` filter** — Formats a number to a fixed number of decimal places:
  `{{ 3.14159 | decimal(2) }}` → `3.14`. Non-numeric values pass through unchanged.

- **`has_slot()` in `{% def %}`** — Inside a `{% def %}` body, `has_slot()` returns `true`
  when the function is invoked via `{% call %}` (i.e. slot content was provided) and `false`
  for direct calls. Enables components to adapt their markup based on slot presence.

- **Error codes** — Every exception now carries an `ErrorCode` enum (`K-LEX-*`, `K-PAR-*`,
  `K-RUN-*`, `K-TPL-*`) that categorizes the error and links to documentation. Access via
  `exc.code` and `exc.code.value`.

- **`format_compact()`** — All `TemplateError` subclasses provide a structured, human-readable
  summary including error code, source snippet, hint, and docs link. Recommended for frameworks
  and logging integrations.

- **Source snippets** — `TemplateRuntimeError` and `UndefinedError` now carry a `source_snippet`
  attribute (`SourceSnippet` dataclass) with the relevant source lines and error pointer.
  `build_source_snippet()` is available for manual snippet construction.

- **Public API exports** — `TemplateRuntimeError`, `ErrorCode`, `SourceSnippet`, and
  `build_source_snippet` are now exported from the top-level `kida` package.

- **Compile-time partial evaluation** — `PartialEvaluator` transforms template ASTs by
  evaluating expressions whose values are known at compile time (e.g. `{{ site.title }}`
  when the Site object is available). Static expressions become `Data` nodes (literal
  strings in bytecode), enabling more aggressive f-string coalescing and eliminating
  per-render dictionary lookups for site-wide constants. The evaluator is conservative —
  any expression it cannot prove static is left unchanged.

- **Block-level recompilation** — `detect_block_changes()` compares two `TemplateNode`
  ASTs and produces a `BlockDelta` describing which named blocks changed, were added, or
  were removed. `recompile_blocks()` patches a live `Template` object by recompiling only
  the affected block functions (standard, streaming, async streaming) without recompiling
  the entire template. Used by Purr's reactive pipeline for O(changed_blocks) updates.

### Changed

- **Dict-safe attribute resolution** — `_safe_getattr` now tries subscript before `getattr` for dict objects. `{{ section.items }}` resolves to `section["items"]` (user data), not the `dict.items` method. Non-dict objects retain the previous `getattr`-first behavior. This prevents dict method names (`items`, `keys`, `values`, `get`, `pop`, `update`) from shadowing user data keys.

- **Lazy analysis imports** — `AnalysisConfig`, `BlockMetadata`, and `TemplateMetadata` are now lazy-loaded via `__getattr__`, avoiding eager import of `kida.nodes` (974 lines of frozen dataclass AST definitions). Results in **48% faster cold-start** for `from kida import Environment`.

- **Compiler mixin extraction** — `CachingMixin`, `WithBlockMixin`, and `PatternMatchingMixin` extracted from monolithic compiler modules, improving maintainability and readability.

- **`template.py` split into `template/` package** — The 1,277-line `template.py` module has been split into focused submodules: `core.py`, `helpers.py`, `introspection.py`, `loop_context.py`, and `cached_blocks.py`.

- **Narrowed type annotations** — Broad `Node` type annotations replaced with specific subclasses throughout `DependencyWalker` and `PurityAnalyzer` visitor methods. `Any` types tightened in template and compiler modules. Broad exception handlers narrowed.

- **CI: replaced mypy with ty** — All type checking now uses Astral's Rust-based `ty` type checker. Fixed all 41 ruff lint errors across the codebase.

- **Sorted `__all__`** — Public API exports in `kida/__init__.py` are now alphabetically sorted for discoverability.

## [0.1.2] - 2026-01-13

### Added

- **RenderContext** — ContextVar-based per-render state management. Isolates internal state (`_template`, `_line`, `_include_depth`, `_cached_blocks`) from user context. User `ctx` dicts are now clean with no internal key pollution. Thread-safe and async-safe via Python 3.14 ContextVar propagation.

- **RenderAccumulator** — opt-in profiling for template rendering. Collects block render times, macro call counts, include/embed counts, and filter usage. Zero overhead when disabled.

  ```python
  from kida import profiled_render

  with profiled_render() as metrics:
      html = template.render(page=page)

  print(metrics.summary())
  # {"total_ms": 12.5, "blocks": {"content": {"ms": 8.2, "calls": 1}}, ...}
  ```

- **Public API exports** — `RenderContext`, `RenderAccumulator`, `profiled_render`, `get_accumulator`, `timed_block`, `render_context`, `get_render_context`, `get_render_context_required` now exported from `kida`.

- **F-string coalescing optimization** — consecutive template outputs are merged into single f-string appends, reducing function call overhead by ~11% in output-heavy templates. Controlled via `Environment.fstring_coalescing` (enabled by default) and `Environment.pure_filters` for custom filter registration.

### Changed

- **Clean user context** — template rendering no longer injects internal keys (`_template`, `_line`, `_include_depth`, `_cached_blocks`, `_cached_stats`) into user context. Users can now safely use `_template` or `_line` as variable names without collision.

### Removed

- `{% do %}` directive — use `{% set _ = expr %}` for side effects instead

## [0.1.1] - 2026-01-12

### Fixed

- **`__html__` protocol support** — `html_escape()` now respects the `__html__` protocol, enabling interoperability with `markupsafe.Markup` and other libraries that implement this standard. Previously, only Kida's native `Markup` class was recognized as safe, causing double-escaping of content from external libraries.

## [0.1.0] - 2026-01-04

### Added

- Initial release extracted from Bengal static site generator
- AST-native compilation — generates `ast.Module` directly (no string manipulation)
- StringBuilder rendering — 25-40% faster than Jinja2's generator yields
- Free-threading ready — GIL-independent via `_Py_mod_gil = 0` for Python 3.14t+
- Modern syntax — unified `{% end %}`, pattern matching, pipelines
- Native async — true async/await support (no `auto_await()` wrappers)
- Built-in caching — `{% cache key %}...{% end %}` directive
- Pipeline operator — `{{ value |> filter1 |> filter2 }}`
- Pattern matching — `{% match %}...{% case %}` syntax
- Explicit scoping — `{% let %}`, `{% set %}`, `{% export %}` semantics
- Template inheritance — `{% extends %}`, `{% block %}`, `{% include %}`
- Bytecode caching — fast cold starts via marshalled code objects
- Thread-safe LRU cache with optional TTL support

### Changed

- Import paths changed from `bengal.rendering.kida` to `kida`

[0.3.1]: https://github.com/lbliii/kida/releases/tag/v0.3.1
[0.3.0]: https://github.com/lbliii/kida/releases/tag/v0.3.0
[0.2.9]: https://github.com/lbliii/kida/releases/tag/v0.2.9
[0.2.8]: https://github.com/lbliii/kida/releases/tag/v0.2.8
[0.2.7]: https://github.com/lbliii/kida/releases/tag/v0.2.7
[0.2.6]: https://github.com/lbliii/kida/releases/tag/v0.2.6
[0.2.5]: https://github.com/lbliii/kida/releases/tag/v0.2.5
[0.2.4]: https://github.com/lbliii/kida/releases/tag/v0.2.4
[0.2.3]: https://github.com/lbliii/kida/releases/tag/v0.2.3
[0.2.2]: https://github.com/lbliii/kida/releases/tag/v0.2.2
[0.2.1]: https://github.com/lbliii/kida/releases/tag/v0.2.1
[0.2.0]: https://github.com/lbliii/kida/releases/tag/v0.2.0
[0.1.2]: https://github.com/lbliii/kida/releases/tag/v0.1.2
[0.1.1]: https://github.com/lbliii/kida/releases/tag/v0.1.1
[0.1.0]: https://github.com/lbliii/kida/releases/tag/v0.1.0
