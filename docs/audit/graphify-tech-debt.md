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
private import and a deleted baseline row. Neither gate sees a private
attribute read. Those remain debt.

There is no module-level or package-level import cycle in `src/kida`.

## Priority

| Priority | Finding | Impact | Effort | Next step |
| --- | --- | --- | --- | --- |
| 1 | Analysis and `kida check` read `Template._optimized_ast` | High | Medium | Publish the facts Chirp already reconstructs |
| 2 | Private token vocabulary in `kida._types` | High | Medium | Done. `Token` and `TokenType` live in `kida.tokens`; `kida._types` re-exports them |
| 3 | Diagnostics and inspection call private `_check` and analysis helpers | Medium | Medium | Give `kida.diagnostics` the public collection it already wraps |
| 4 | `import kida.diagnostics` constructs `Environment` | Medium | Low | Import `Environment` inside `diagnose_source` |
| 5 | Cross-package sentinels and regexes | Medium | Low | Replace four private imports with public helpers |
| 6 | `Loader`, `Filter`, and `Test` are unchecked protocols | Medium | Medium | Check registration against the protocol |
| 7 | CLI uses `argparse._SubParsersAction` | Low | Low | Subclass the public parser action |

## 1. The compiled tree is a private analysis API

`_check.py` reads `tpl._optimized_ast` while collecting diagnostics, including
at `src/kida/_check.py` around the calls that also read
`env._collect_imported_def_metadata` and `env._lexer_config`. `inspection.py`
reads `template._filename` and `template._source`. Graphify ranks `Node` as
the largest hub (189 edges) in `src/kida/nodes/base.py`.

Kida 0.12 keeps the tree by default, and Chirp's contract rules walk it for
macro calls, fragment scope, unreachable blocks, and shapes. The public
metadata does not carry block parent or occurrence. Chirp therefore keeps a
compatibility adapter. A supported metadata or visitor API would retire that
adapter. The import ratchet does not see these attribute reads, so a new
`_optimized_ast` use would still pass `make check-internal-imports`.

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

`src/kida/diagnostics.py` lazy-imports `collect_check_diagnostics`,
`collect_source_diagnostics`, and `_exception_diagnostic` from `kida._check`.
`src/kida/inspection.py` imports seven private helpers from `_check` and seven
from `kida.analysis` (`_parse`, `_context_key`, `_OwnedTemplate`, and others).
`_check.py` in turn imports private converters from `_diagnostic_adapters` and
`_RootInventory` from inspection.

The public module is the right seam. The implementation behind it is a ring of
underscore names across `_check`, `inspection`, `analysis`, and
`_diagnostic_renderers` (14 baseline rows into `_check`, 7 into analysis, 7
into the adapters). Tests that patch those helpers will keep the private names
stable by accident. Fold the collection entry points onto `kida.diagnostics`
and stop exporting the underscore helpers to the other packages.

## 4. Diagnosing one string imports the renderer

`src/kida/diagnostics.py` imports `Environment` at module level and uses it
for an `isinstance` check inside `diagnose_source`. That pulls environment,
filters, the lexer, and the template package into `import kida.diagnostics`.
The check can import `Environment` inside the function that needs it, or
accept any object that provides the lexer and loader facts the docstring
already names.

`import kida` itself still names 42 modules at module level, including
environment, the lexer, the template package, and `kida.sandbox`. The earlier
runtime measurement is in
[basic-render-import-boundary.md](basic-render-import-boundary.md). This scan
did not find a cycle. It did find that the diagnostics import adds another
way to pay that cost before a template is parsed.

## 5. Four private cross-package values are doing public jobs

These baseline rows are small and user-visible in behavior only if a move
changes identity or matching:

| Site | Private name | Why it leaks |
| --- | --- | --- |
| `src/kida/environment/tests.py` | `kida.template.helpers._Undefined` | `defined` / `undefined` tests depend on a private sentinel |
| `src/kida/sandbox.py` | `kida.template.helpers._MISS` | The sandbox looks for a private missing-value marker. The baseline count is 2 |
| `src/kida/coverage.py` | `kida.render_context._coverage_data` | Coverage reaches into render-context storage and patches `_active_count` |
| `src/kida/template/core.py` | `kida.render_context._make_render_context` | Template execution constructs a private context. The template steward owns both files; the package split still makes the helper private |
| `src/kida/environment/filters/_terminal.py` | `kida.utils.terminal_boxes._STYLES` | Terminal filters use a private style table |
| `src/kida/template/helpers.py` | `kida.utils.html._SPACELESS_RE` | Whitespace stripping depends on a private regular expression |
| `src/kida/compiler/statements/i18n.py` | `kida.environment.core._identity_gettext` | The compiler calls a private environment helper |

Give each a public function or constant in the owning package, then delete the
baseline row. The ratchet fails until that row is removed, which is the
intended cleanup signal.

## 6. Protocols describe the extension points and nothing checks them

`src/kida/environment/protocols.py` defines `Loader`, `Filter`, and `Test`.
The module says they are not `@runtime_checkable` and are not used with
`isinstance`. `Filter` and `Test` are only `__call__`. A loader registered at
runtime can omit `get_source` or `list_templates` until the first render.
`CompilerCoreProtocol` and `ParserCoreProtocol` type mixin hosts, and several
host fields are `Any` (`compiler/_protocols.py` types `_blocks` as
`dict[str, Any]`). They do not participate in rendering.

The missing check is at `Environment` registration: reject a loader, filter,
or test that does not match the protocol, with a diagnostic that names the
missing attribute. That is separate from making the mixin protocols stricter.

## 7. The CLI subclasses a private argparse type

`src/kida/_cli/parser.py` imports `argparse._SubParsersAction`. That is
CPython's private class. A small public `argparse.Action` subclass, or the
supported subparser API, removes the dependency on an underscore name that
can move between Python releases.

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
