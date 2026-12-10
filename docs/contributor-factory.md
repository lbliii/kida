# Running the Kida contributor factory

Start from a render someone can repeat. “An untrusted value in HTML stays escaped, and a trusted `Markup` value stays raw” gives a planner, implementer, and reviewer the same target. A full-template render, a single block, and a terminal surface are different observations. Prove the one the change actually reaches.

## Start a session

From the repository root, install the locked development environment with `uv sync --group dev --frozen`. The root agent map and the nearest map on the changed path name the owner and the focused check. [Root map](../AGENTS.md) · [Syntax and API reference](../site/content/docs/) · [Human contributor guide](../CONTRIBUTING.md)

A maintainer can paste this into a new session:

> Read the root map and the nearest map for my change. Record the revision, the render entry point, and the expected output. Name the owning files, one input that must escape or fail, one nearby input that must render, and the smallest check that distinguishes them. Honor stop-and-ask for public API, syntax, sandbox, and free-threading changes. Resolve those decisions before implementation. Have an independent reviewer exercise the claimed entry point and its nearby control. Return the revision, commands, what the proof covers, and what remains unobserved.

| When | Who does what | What the next person receives |
| --- | --- | --- |
| Choosing work | The maintainer or planner names one user-visible render outcome. A direct request can specify the work. | Entry point, paired inputs, owner, and exclusions. |
| Resolving design | The planner traces the entry point through the lexer, parser, node, compiler, and the runtime helper the surface actually calls. | Exact path, two observable outputs, and a focused check. |
| Implementing | One implementer owns each changed path. Shared parser, compiler, or public-export edits stay in one change. | Diff, before/after render, collateral, and any skipped check. |
| Reviewing | A separate reader runs the claimed command on that revision, including the nearby control. | Revision, assertions, remaining work, and its owner. |

For an ambiguous handoff, give a fresh reader only the brief and ask what they would change and how they would test it. Fix the brief when that answer would ship or test the wrong thing.

## Choose proof the reader can repeat

| Surface | Paired observation | Starting point |
| --- | --- | --- |
| HTML | Render `{{ name }}` with `name="<b>"` and with `Markup("<b>ok</b>")`. The first result contains an escaped tag. The second contains the raw tag. | [Markup security tests](../tests/test_markup_security.py) |
| Block | Render the same block through `render()` and `render_block()`. Compare the fragment, not only the full page. | [Block render tests](../tests/test_render_block.py) |
| Terminal or Markdown | Render the same template on the surface the change reaches and on HTML. Record intentional differences. | [Surface parity tests](../tests/test_render_surface_parity.py) |

```sh
uv run pytest tests/test_markup_security.py tests/test_render_block.py -q
```

Read the assertion in a passing test before treating it as proof. An HTML escape check does not establish terminal width, and a block render does not establish the full page.

## Review an import boundary

Kida’s installed package has an empty runtime dependency list, and one package does not import another package’s private names without a recorded allowance. Both rules run before the full suite.

```sh
make preflight
```

`make preflight` is the cheap gate. It runs Ruff, both import checks, the Template privacy check, and `ty`. It does not run the full suite. In CI, the `preflight` job runs Ruff, format, and those import checks, and the pytest jobs wait for it. `ty` stays in the `Type Check (ty)` job. Install the pre-push hook with `uv run pre-commit install --hook-type pre-push` so `make preflight` also runs before a push.

`make check-runtime-imports` reads production Python under `src/kida` and rejects a third-party import. Flask, Starlette, and Django may be imported only inside a function under `src/kida/contrib`. `wcwidth` may be imported only inside a function and an `ImportError` handler. A literal `importlib.import_module` of a standard-library or `kida` module is allowed. A dynamic import must be a lookup in a literal map of those modules, as the CLI command table is.

The allowed fixture is a standard-library import, a `kida` import, a function-local framework import in `contrib`, and a guarded `wcwidth` import. The failing fixture is `import requests`, a module-level framework import, an unguarded `wcwidth` import, and `importlib.import_module("hypothesis")`. Tests live in [tests/test_runtime_imports.py](../tests/test_runtime_imports.py).

`make check-internal-imports` rejects a new import of another top-level package's private module or symbol. Imports that stay inside one package are allowed. The cross-package sites that remain are frozen in [scripts/internal_import_baseline.json](../scripts/internal_import_baseline.json). A new site fails. A site that disappears fails until that row is removed, so the allowlist cannot silently grow. Tests live in [tests/test_internal_imports.py](../tests/test_internal_imports.py).

For a caller question that crosses files, build the optional local graph and query one symbol. The first build can download the pinned public Graphify extractor and a separate standard CPython 3.13 interpreter. Queries read the local index. The index records HEAD and ignores uncommitted edits. Rebuild after changing commits.

```sh
make source-map
uv run python scripts/source_map.py neighbors src/kida/template/core.py --symbol Template
```

[Source map](../scripts/source_map.py) · [Graphify](https://github.com/Graphify-Labs/graphify)

The graph can point at a suspicious edge. It can also miss a runtime dispatch or a private attribute reached through an object. A public-looking module can still be outside the supported API. Follow the import to the render the caller actually performs, then replay `import kida` in a fresh interpreter when the question is what startup loads. [Basic-render import boundary](audit/basic-render-import-boundary.md)

`make check-template-privacy` rejects a new private attribute read or write on `Template` from outside `kida.template`. Names only Template stores, such as `_optimized_ast`, are flagged on any receiver. Names shared with other classes, such as `_source` and `_filename`, are flagged when the receiver looks like a template (`template`, `tpl`, `included`, or a name containing `template`). A non-literal `getattr` on that kind of receiver is recorded as `Template.<dynamic>`. The template package is the owner and is not flagged. The remaining mutations are frozen in [scripts/template_privacy_baseline.json](../scripts/template_privacy_baseline.json): the environment assigns compile warnings, and block recompile updates the compiled namespace. A new site fails. A site that disappears fails until that row is removed. Tests live in [tests/test_template_privacy.py](../tests/test_template_privacy.py).

Private attribute reads on objects other than `Template` still do not appear in these gates. Those crossings stay in the [tech-debt report](audit/graphify-tech-debt.md).

## Close the review

Record the revision, paired outputs, exact commands, and any skipped surface, optional extra, or browser check. Include the independent review result and any repair it caused.

```text
Claim and revision:
Entry point and paired outcomes:
Expected failing assertion / baseline / changed / restored:
Independent review and resulting fix:
What remains unobserved:
```

Downstream-observable contract changes use the record in [downstream-pilot-policy.md](downstream-pilot-policy.md). This factory change does not alter render behavior:

```text
No downstream pilot: no downstream-observable contract changed;
replacement proof: uv run pytest tests/test_runtime_imports.py tests/test_source_map.py -q;
affected contracts: none.
```
