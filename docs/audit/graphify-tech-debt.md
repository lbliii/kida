# Graphify tech-debt report

Status: planning record. This change does not alter render behavior.

Evidence: Graphify `0.9.112` via `scripts/source_map.py build` on commit
`060c1ba64192`. The extractor read 169 committed Python files and produced
4,181 nodes and 9,157 edges. The committed index keeps call, reference, and
use edges (3,599 after that filter). Import edges in that index collapsed to
2, so the import findings below come from an AST scan of `src/kida`, not from
Graphify's import relation. Call hubs from the Graphify index are cited where
they show a hot type.

```text
No downstream pilot: documentation or planning changed without changing normative behavior;
replacement proof: uv run pytest tests/test_runtime_imports.py tests/test_internal_imports.py tests/test_source_map.py -q;
affected contracts: none.
```

The new gates freeze two boundaries. `make check-runtime-imports` rejects a
third-party import. `make check-internal-imports` rejects a new cross-package
private import and a deleted baseline row. `make check-template-privacy`
rejects a new cross-package private attribute read or write on `Template`.
Private attribute reads on other objects are still outside these gates.

There is no module-level or package-level import cycle in `src/kida`.

## Priority

| Priority | Finding | Impact | Effort | Next step |
| --- | --- | --- | --- | --- |
| 1 | Analysis and `kida check` read `Template._optimized_ast` | High | Medium | Done: `Template.optimized_ast`, `source`, and `environment`, plus `make check-template-privacy` |
| 2 | Private token vocabulary in `kida._types` | High | Medium | Done. `Token` and `TokenType` live in `kida.tokens`; `kida._types` re-exports them |
| 3 | Diagnostics and inspection call private `_check` and analysis helpers | Medium | Medium | Resolved. See §3. Adapter converter rows remain |
| 4 | Fixed. `import kida.diagnostics` no longer constructs `Environment` | Medium | Low | Guarded by `tests/test_diagnostics_import_boundary.py` |
| 5 | Cross-package sentinels and regexes | Medium | Low | Done. Remaining rows are the inventory in §3a |
| 6 | `Loader`, `Filter`, and `Test` are unchecked protocols | Medium | Medium | Fixed: registration checks the call shape |
| 7 | CLI used `argparse._SubParsersAction` | Low | Low | **Resolved.** Commands are configured on the public `ArgumentParser` returned by `add_parser` |

## 1. The compiled tree is a private analysis API

Status: fixed.

`Template.source`, `Template.optimized_ast`, and `Template.environment` are
the read-only inspection surface, next to the existing `Template.filename`.
`kida check`, root inspection, analysis, the render explain path, and the
auto-reload staleness check read those properties. The collector now lives in
`src/kida/diagnostic_collection.py` and uses the same public properties.
Rendering still uses the compiled function. The private attributes remain, so
Chirp's `compiled_template_tree()` adapter keeps working.

`make check-template-privacy` rejects a new cross-package private attribute
read or write on `Template`, and a baseline row that disappears. Names that
only `Template` stores are flagged on any receiver. Names shared with other
classes (`_source`, `_filename`, `_name`, `_declared_definitions`) are flagged
when the receiver looks like a template. A non-literal `getattr` on that kind
of receiver is `Template.<dynamic>`. The `kida.template` package is the owner
and is not flagged. `scripts/template_privacy_baseline.json` keeps seven rows:
block recompile's writes to the compiled namespace and block maps, and the
environment's two assignments of `_compile_warnings`. No import-baseline rows
were removed.

Downstream pilot: Chirp owns the private-tree adapter this surface replaces.

- Consumer and fixture: pinned `tests/templating/test_kida_multi_root_pilot.py` at `3e56ce273cf6ec3cb73c6ce8decef2f78e6dc1f5`, plus `compiled_template_tree()` in `src/chirp/contracts/_kida_ast.py` at `05d42f6a7d00c35bb2b21b998e7bf33d7ac28a34`.
- Provenance: candidate Kida checkout, `kida.__file__` under that checkout's `src/kida`, Python 3.14.10 free-threaded, `PYTHON_GIL=0` (`sys._is_gil_enabled()` is false). `scripts/verify_downstream_override.py --checkout` passed before the pinned test.
- Sensitivity: the adapter still returns `Template._optimized_ast`, and that object is `Template.optimized_ast`. `Hello {{ name }}` renders `Hello &lt;b&gt;` for `"<b>"` and `Hello <b>ok</b>` for `Markup("<b>ok</b>")`. `main` has no `optimized_ast` property.
- Result: the pinned pilot passed (`..`). The adapter identity assertion passed. No Chirp change is required. The adapter can switch to `template.optimized_ast` when it wants to.

`estimate_template_weight()` now applies its documented source-size factor because `Template.source` exists. No in-repo render path calls it. A template of 6,000 characters weighs 1.1; a short template stays 1.0.

The original finding:

`_check.py` reads `tpl._optimized_ast` while collecting diagnostics, including
at `src/kida/_check.py` around the calls that also read
`env._collect_imported_def_metadata` and `env._lexer_config`. `inspection.py`
reads `template._filename` and `template._source`. Graphify ranks `Node` as
the largest hub (189 edges) in `src/kida/nodes/base.py`.

Kida 0.12 keeps the tree by default, and Chirp's contract rules walk it for
macro calls, fragment scope, unreachable blocks, and shapes. The public
metadata does not carry block parent or occurrence. Chirp therefore keeps a
compatibility adapter. `Template.optimized_ast` is the read that adapter can
switch to. The import ratchet still does not see attribute reads;
`make check-template-privacy` does, for `Template`.

## 2. `Token` lives in a private module and is a public export

Status: done.

`src/kida/__init__.py` used to import `Token` and `TokenType` from `kida._types`
and re-export them. The lexer and every parser module did the same. That was
32 of the 71 baseline rows. Graphify ranks `Token` second (96 edges) and
`TokenType` tenth (40) on the scan recorded above.

`Token` and `TokenType` are now defined in public `kida.tokens`. The package
root imports them from there. `kida._types` re-exports the same objects, so
`from kida._types import Token, TokenType` still returns those classes.
In-repo callers import `kida.tokens`. The 32 `_types` rows are gone from
`scripts/internal_import_baseline.json`. `KEYWORDS` and `PRECEDENCE` stay in
`kida._types`. Nothing outside that module imports them, so they were not
baseline rows and this change does not move them.

`import kida` loads `kida.tokens` and does not load `kida._types`. The class
`__module__` is `kida.tokens`. Object identity is shared across `kida.Token`,
`kida.tokens.Token`, and `kida._types.Token`, so a pickle written when the
class lived in `kida._types` still loads. Rendering and token values are
unchanged.

Downstream default branches: `lbliii/chirp` `tests/test_debug_page.py` imports
`Token` and `TokenType` from `kida._types` and keeps working through the
re-export. `lbliii/furatena`, `lbliii/milo-cli`, and `lbliii/bengal` have no
`kida._types` import.

```text
No downstream pilot: no downstream-observable contract changed;
replacement proof: tests/test_token_public_module.py and the lexer/parser suites;
affected contracts: none.
```

## 3. The diagnostics facade still calls private collectors

Status: resolved for the diagnostics and inspection crossings. No render or
diagnostic behavior change.

`kida.diagnostics` stays the supported programmatic API
(`diagnose_source`, `diagnose_directory`, `diagnostic_from_exception`). It does
not gain `CheckResult` or the check command's phase text and exit codes.
`kida.diagnostic_collection` is the in-repo collection contract those facades,
multi-root inspection, the check command, and the text/JSON/SARIF renderers
call. Its `__all__` is the seam: `CheckResult`, `collect_check_diagnostics`,
`collect_source_diagnostics`, `collect_inventory_diagnostics`,
`exception_diagnostic`, `exception_template_path`,
`loader_ownership_diagnostic`, and `with_inventory_metadata`. That module is
not exported from `kida`.

Collection no longer imports `inspection._RootInventory`. It accepts the
inventory through a structural protocol, and inspection keeps the concrete
record. `kida.analysis.advice` is the in-repo advice contract inspection uses
for context sorting, open extraction, profiled parsing, owned templates,
flattening, and enrichment. The private helpers stay in their analysis
modules and are not added to `kida.analysis.__all__`.

Baseline rows removed: every `kida._check` import from `diagnostics`,
`inspection`, `_cli/check`, and `_diagnostic_renderers`; inspection's seven
private analysis imports; and `kida.inspection._RootInventory`. The seven
`_diagnostic_adapters` converter imports and
`kida.template.introspection._collect_def_metadata` moved with the collector
to `src/kida/diagnostic_collection.py` and stay baselined. The check command
now imports the public-named `kida.inspection.collect_root_check_result`; see §3a for the 12 rows that remain.

```text
No downstream pilot: internal refactors, tests, docs, type-only cleanup, or performance work with no observable contract change;
replacement proof: uv run pytest tests/test_diagnostic_collection_contract.py tests/test_public_diagnostics.py tests/test_check_diagnostic_formats.py tests/test_multi_root_inspection.py tests/analysis/test_extraction_advice.py tests/analysis/test_encapsulation_advice.py tests/test_internal_imports.py -q;
affected contracts: none.
```

## 3a. Remaining private cross-package imports

The baseline in `scripts/internal_import_baseline.json` holds 12 rows. Three
more were closed by giving the owning module a public name for the function
(a rename, same object, no new export from `kida`):

| Closed row | Public name |
| --- | --- |
| `kida.render_context._make_render_context` | `kida.render_context.make_render_context` |
| `kida.template.introspection._collect_def_metadata` | `kida.template.introspection.collect_def_metadata` |
| `kida.inspection._collect_root_check_result` | `kida.inspection.collect_root_check_result` (not in `__all__`; in-repo contract) |

Each remaining row has a disposition:

| Rows | Importer | Disposition |
| --- | --- | --- |
| `_diagnostic_renderers.render_check_json`, `render_check_sarif`, `render_check_text` | `_cli/check.py` | Keep, documented exception. The module is private by design and its functions already have public names. Moving it would add a public module for the check command only. |
| `_diagnostic_renderers.diagnostic_to_dict` | `_cli/components.py` | Keep, same reason. |
| `_cli.bootstrap.main` | `cli.py` | Keep. The console-script entry point lazily dispatches into the private CLI package so `import kida` stays light. |
| `_diagnostic_adapters.convert_*` (seven rows) | `diagnostic_collection.py` | Keep, documented exception. `diagnostic_collection` is the only caller and is the in-repo seam; the adapters are its private implementation. |

No row needs a new public export, so the 1.0 freeze list is unchanged.

### Template privacy gate and Chirp

`make check-template-privacy` has no `Template._optimized_ast` rows left, so every in-repo
caller already reads `Template.optimized_ast`. The remaining gate rows are
`block_recompile.py` and `environment/core.py` reads inside Kida's own compiler.
Chirp's adapter can switch to `template.optimized_ast` (the pinned pilot already
proved the two are the same object). No Chirp change is required; a Chirp
follow-up issue is not opened by this change.

### Private reads on non-Template objects

These remain outside every gate. A gate for them needs a receiver-type
analysis that the AST scripts do not have, so it is left as a follow-up
rather than guessed at here.

## 4. Diagnosing one string imports the renderer

Status: fixed.

`diagnose_source` still checks `environment` with `isinstance` against
`kida.environment.Environment` and still raises `TypeError` for anything else.
The class is imported inside that function. The annotation stays
`Environment | None`. A module-level union stand-in exists only so
`get_type_hints(diagnose_source)` can resolve that name; evaluating the union
loads the real class, and importing the module does not.

`tests/test_diagnostics_import_boundary.py` stubs `kida/__init__.py` and
imports `kida.diagnostics`. The loaded module list must be `kida` and
`kida.diagnostics`.

`import kida` still loads the renderer through `src/kida/__init__.py`, so a
normal `import kida.diagnostics` still executes that initializer first. This
item does not change that path. See
[basic-render-import-boundary.md](basic-render-import-boundary.md). On
CPython 3.14.2 free-threaded, with one warmup discarded and ten samples, an
isolated import of `kida.diagnostics` (initializer stubbed) went from 39
modules and a 55.4 ms median to 2 modules and a 17.8 ms median. The same
comparison for a normal `import kida.diagnostics` stayed at 44 modules and
about 74 ms, because the initializer already imported `Environment`.

```text
No downstream pilot: no downstream-observable contract changed;
replacement proof: uv run pytest tests/test_diagnostics_import_boundary.py tests/test_public_diagnostics.py -q;
affected contracts: none.
```

## 5. Cross-package sentinels and helpers

Status: done for the six symbols below. `_make_render_context` is now
`kida.render_context.make_render_context` (renamed, same object, no remaining
private name). See §3a.

Each symbol keeps its original object. Cross-package callers use a public
name in the owning module. The underscore name stays importable and is that
same object, so `isinstance`, `is`, and ContextVar identity do not change.

| Former private import | Sanctioned home | Why this shape |
| --- | --- | --- |
| `kida.template.helpers._Undefined` | `Undefined` in `kida.template.helpers` | Alias of the class. `__name__` stays `_Undefined`, so exception text is unchanged. `defined` / `undefined` import `Undefined`. |
| `kida.template.helpers._MISS` | `MISSING` in `kida.template.helpers` | Alias of the miss sentinel. Sandbox lookups use `is MISSING`, the same object helper lookups use. |
| `kida.render_context._coverage_data` | `get_coverage_data`, `set_coverage_data`, `reset_coverage_data` | The ContextVar stays private. The accessors call `.get(None)`, `.set`, and `.reset` on that same variable. |
| `kida.utils.terminal_boxes._STYLES` | `STYLES` in `kida.utils.terminal_boxes` | `MappingProxyType` over the private dict. Lookups return the same `BoxChars`. `_STYLES` remains the dict. |
| `kida.utils.html._SPACELESS_RE` | `kida.utils.html.spaceless` | The template helper calls the existing public function, which already applies this regex and `strip`. The regex stays private. |
| `kida.environment.core._identity_gettext` | `identity_gettext` in `kida.environment.core` | Alias of the same function, so `Environment._gettext is identity_gettext` and `{% trans %}` folding stay valid. `__name__` stays `_identity_gettext`. |

Baseline rows removed:

- `src/kida/compiler/statements/i18n.py` → `kida.environment.core._identity_gettext`
- `src/kida/coverage.py` → `kida.render_context._coverage_data`
- `src/kida/environment/filters/_terminal.py` → `kida.utils.terminal_boxes._STYLES`
- `src/kida/environment/tests.py` → `kida.template.helpers._Undefined`
- `src/kida/sandbox.py` → `kida.template.helpers._MISS`
- `src/kida/template/helpers.py` → `kida.utils.html._SPACELESS_RE`

```text
No downstream pilot: no downstream-observable contract changed;
replacement proof: uv run pytest tests/test_cross_package_sentinels.py tests/unit/test_environment_tests.py tests/test_i18n.py tests/test_i18n_extraction.py tests/test_internal_imports.py -q;
affected contracts: none.
```

Render output, diagnostics, and the private names' object identity are unchanged.
No site, example, schema, or benchmark change: `{% spaceless %}` still calls the
same substitution, and the coverage accessors run only while a collector is active.

## 6. Protocols describe the extension points and nothing checks them

Status: **fixed**. `Loader`, `Filter`, and `Test` are `@runtime_checkable`.
Configuring a loader (`Environment(loader=...)` or `env.loader = ...`) and
registering a filter or test (`add_filter` / `add_test`, `update_filters` /
`update_tests`, `env.filters` / `env.tests` item assignment and `update`, the
decorators, extension `get_filters` / `get_tests`, and `FunctionLoader`)
raises `TypeError` when the object cannot answer the call Kida makes. The
message names the missing method or the signature that does not bind.
Rendering does not repeat the check. A signature `inspect` cannot read is
accepted so builtins such as `int` keep working. Private `_filters` /
`_tests` writes are not registration and stay unchecked.

Known consumers (chirp, chirp-ui, furatena, bengal, milo-cli) register
built-in loaders or classes with both methods, and filters/tests whose first
parameter is positional (`qs(base, **params)`, `bem(...)`, `_identity(value,
*args, **kwargs)`, `dateformat(date, format=...)`). Milo assigns cell filters
on the private `_filters` dict; those callables match the same positional
rule, and that private path is intentionally not hooked.

The paragraphs below are the original finding.

`src/kida/environment/protocols.py` defines `Loader`, `Filter`, and `Test`.
The module originally said they are not `@runtime_checkable` and are not used
with `isinstance`. `Filter` and `Test` are only `__call__`. A loader registered
at runtime could omit `get_source` or `list_templates` until a later call.
`CompilerCoreProtocol` and `ParserCoreProtocol` type mixin hosts, and several
host fields are `Any` (`compiler/_protocols.py` types `_blocks` as
`dict[str, Any]`). They do not participate in rendering.

The missing check was at `Environment` registration: reject a loader, filter,
or test that does not match the protocol, with a diagnostic that names the
missing attribute. That is separate from making the mixin protocols stricter.

## 7. The CLI subclasses a private argparse type

Status: resolved.

`src/kida/_cli/parser.py` named `argparse._SubParsersAction` on every
subcommand registrar. That class is private to CPython. The CLI did not
override subparser dispatch; the annotation was the only dependency, and a
later Python can rename or reshape it.

Command setup now uses the public `ArgumentParser.add_subparsers` and
`add_parser` methods. Each configurator accepts the public `ArgumentParser`
that `add_parser` returns, so the private action is neither named nor
subclassed. Help text, command names, flags, and exit codes are unchanged.
`tests/test_cli_command_modules.py` locks that surface and rejects a private
`argparse` name in the parser module.

## What this pass did not treat as debt

- No import cycle turned up in the module-level or package-level graph.
- Graphify's largest hubs (`Node`, `Token`, `Expr`, `Diagnostic`, `ErrorCode`)
  are central types, not accidental coupling, except `Token` as covered above.
- Same-package private imports, including `environment.filters` importing
  `_impl`, stay inside the owning package and are outside the ratchet.
- Exception-message and bare-`except` ratchets from the other repositories
  are already covered here by Ruff `S110` and `S112`.

Rebuild the map with `make source-map` after the commit under review moves.
The index is local and is not committed.
