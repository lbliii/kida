# Docs navigation and fragment audit

Warm rendering of a Furatena Vanilla page fell from 35.0 ms to 3.1 ms with automatic reload off. The candidate also refreshed the content fragment after every targeted layout edit. The [follow-up](#follow-up-validation) resolved all three remaining issues and two stream failures.

## Consumer pilot

Furatena owns the page, navigation component, include and four levels of inheritance exercised here. Its Vanilla views give a direct test of the HTML contract without starting a server. The runner reads seven pinned templates from Git, copies them into temporary directories, and builds 24 sections from the first 1,024 sorted Markdown paths in a 4,055-document Datadog English tree. Each leaf has title, href and active fields and omits children, following Furatena's catalog loader. Application helpers and the trusted body filter are stubs. This measures Kida rendering only. No consumer changes are needed.

The same script ran against an export of the base and the clean implementation checkpoint. To replay the original comparison, run the following from the first implementation checkpoint with the locked development environment installed. The baseline exits with `Stale output detected` after printing its measurements.

```sh
base=b3ec620e54717cba2d93b9bc36e21572ed16344d
candidate=4ed14d4804252f013cce1b6a8fe2aa1347fd4959
consumer=820fcbeb50eed5a22e7770744998d2535ea28a54
scratch=$(mktemp -d)
git archive "$base" src/kida | tar -x -C "$scratch"
git diff --exit-code "$candidate" -- src/kida benchmarks/benchmark_docs_navigation.py
set -- benchmarks/benchmark_docs_navigation.py /Users/lbeezr/Developer/furatena /tmp/fura-dd-en3/content --revision "$consumer"
PYTHONPATH="$scratch/src" .venv/bin/python "$@"
.venv/bin/python "$@"
```

The recorded imports were `/tmp/kida-audit.Xz0kcR/b3ec620/src/kida/__init__.py` and `/Users/lbeezr/.codex/worktrees/kida-50x-audit/kida/src/kida/__init__.py`. Both runs used macOS 27.2.1 arm64 and CPython 3.14.2 free-threaded, GIL disabled, Clang 21.1.4. These are development measurements on a shared host. The project's Linux 3.14t baselines were untouched.

Each cell gives the median of seven samples in milliseconds, base → candidate. Warm leaf loads average 100 calls per sample and content fragments average 20. Cold means a new environment with bytecode caching disabled in an already running interpreter. An edit changes the file size and excludes writing time. With reload off, the timer includes explicit invalidation of only the edited name.

| Operation | Reload off | Reload on |
| --- | ---: | ---: |
| Cold environment and leaf load | 0.455 → 0.460 | 0.470 → 0.541 |
| Cold environment and full page | 58.77 → 27.24 | 61.85 → 30.37 |
| Warm leaf load | 0.00036 → 0.00036 | 0.03350 → 0.03353 |
| Warm full page | 35.01 → 3.10 | 38.19 → 4.74 |
| Warm page_root including navigation | 35.05 → 2.66 | 37.34 → 4.22 |
| Warm content only | 0.0647 → 0.0664 | 1.110 → 0.518 |
| Two concurrent workers, each rendering a page and its content | 51.49 → 6.63 | 54.32 → 8.61 |
| Navigation include edit to page_root | 41.18 → 6.27 | 42.42 → 7.00 |
| Inherited home edit to content | stale → 2.32 | 3.94 → 3.57 |

Initial HTML was byte-identical across revisions and modes (SHA-256 `aa70456f8110ebd7c347bb767c0e8d0f5af34bd671ec6c42245a5a41b5c7ebee`). The runner checks both fragments against the full page, escaped titles and hrefs, raw trusted markup and distinct per-worker titles. No cold leaf improvement was demonstrated. Tiny inherited lookups incur parent identity checks. A separate three-template DictLoader control using `benchmarks.test_benchmark_inherited_blocks._build_env` measured sidebar render at 3.10 → 3.19 µs and list_blocks at 0.10 → 0.39 µs (median of five runs of 10,000 calls).

## Steward findings

All findings below were reproduced locally with high confidence. The maps consulted were root, public, compiler, template, environment, tests, benchmarks and docs. No independent reviewer participated.

1. **P1 · Template · stale inherited blocks.** With reload off, clearing only views/home.html updated full pages but missed every content fragment in the base replay. With reload on, a changing loader could supply different revisions for the block and its setup. `src/kida/template/inheritance.py:82` checks cached ancestor identity and returns the chain together with its block map. The fragment scaffolds in `template/core.py` reuse that chain. All edited fragments matched on replay. `tests/test_fragment_reload.py` exercises targeted and full clears, sync and async fragments, block additions and removals, and a paused in-flight render. There is no transaction across independently changing files.
2. **P1 · Compiler · optional fields.** Profiling showed `template/helpers.py:243` collecting names, matching typos and formatting source for misses that `??` discards. `compiler/expressions.py:707` uses a sentinel only for the final dot lookup. Template initialization retains the installed sandbox getter. `tests/test_coalesced_attribute.py` checks skipped diagnostics, ordinary strict failures, lazy defaults, escaping and sandbox denial. The private bytecode compatibility tag changed because generated code references a new helper. Writable caches rebuild on demand. Rebuild sealed precompiled bundles with the matching runtime before rollout.
3. **P2 · Environment · hidden overrides.** A cached file's unchanged timestamp masked a new higher-priority memory source. `environment/core.py:1676` rechecks the selected source when a resolver stops returning the file. The pilot switched the real navigation include from file to memory. The base missed the override and the candidate displayed it on both surfaces. `tests/test_kida_auto_reload.py` covers identical starting bytes and switching back.

## Follow-up validation

All three original controls below reproduced on the first implementation batch. The follow-up fixes them in priority order. The Furatena pilot now performs the edits in an in-memory override of the pinned Vanilla templates. It also checks sync and async stream output against the rendered page, including the escaped badge.

| Finding | Before | After | Regression proof |
| --- | --- | --- | --- |
| P1 · Relative paths | Full page selected the layout's badge, fragment selected the view's | Both select the defining view's badge, including relative imports in setup and blocks | `tests/test_relative_blocks.py` |
| P2 · Stale structure | Renaming the home view's content override left the original block map | The report lists the new block and the restored base content hash | `tests/test_structure_edits.py` |
| P2 · Wrong source | A typo in the home view pointed to the shell or leaf page | Both report `views/home.html` line 7 with the exact snippet and title suggestion | `tests/test_inherited_diagnostics.py` |

The fixture intentionally renames an override to a name absent from its parent. The resulting author warning about an unmatched override is expected. The structure test also checks automatic reload, targeted invalidation, full clearing, LRU eviction, missing parents, and analysis of previously retained template objects. Only the current revision's metadata can be reused. Checking a report now revisits its literal parents and compares the current report with the cached value.

The diagnostic tests exposed two stream failures. Compiling a nested block as a plain yield emitted a generator object and skipped the override. The compiler now delegates to the selected stream function, with a nested override and slot case in `tests/test_render_surface_parity.py`. Closing a nested async stream early could also reset a context token in a different task. Nested async streams now restore the context before yielding each chunk. The error tests check early closure, native arithmetic errors, and preservation of original exception types inside fallback blocks.

No runtime dependency, public signature, language syntax or consumer edit was needed. Rebuild sealed bytecode bundles for this compiler revision. Writable caches use a fresh compatibility tag.

### Follow-up replay

The same macOS host, Python build, GIL setting, Furatena revision, fixture and timing method apply. The follow-up base resolved to `/tmp/kida-followup.rhUjw3/base/src/kida/__init__.py`. The candidate import path is unchanged from the first run. The base exited with an output, manifest or diagnostic mismatch. The candidate passed, with identical unedited full-page HTML on both revisions. Run from the follow-up checkout.

```sh
base=ac27865d747556cb7d4c8b74d32aa7e31ae5f4de
candidate=968d54984a2bd6eba17ba7a1e809d0c07846fa15
consumer=820fcbeb50eed5a22e7770744998d2535ea28a54
scratch=$(mktemp -d)
git archive "$base" src/kida | tar -x -C "$scratch"
git diff --exit-code "$candidate" -- src/kida benchmarks/benchmark_docs_navigation.py
set -- benchmarks/benchmark_docs_navigation.py /Users/lbeezr/Developer/furatena /tmp/fura-dd-en3/content --revision "$consumer"
PYTHONPATH="$scratch/src" .venv/bin/python "$@"
.venv/bin/python "$@"
```

| Follow-up operation, median ms | Reload off | Reload on |
| --- | ---: | ---: |
| Cold full page | 24.99 → 25.05 | 25.94 → 27.61 |
| Warm full page | 2.98 → 3.03 | 5.05 → 4.30 |
| Warm content only | 0.065 → 0.081 | 0.652 → 0.608 |
| Concurrent page and content pair, two workers | 7.03 → 6.43 | 9.04 → 8.86 |

Revalidation and source attribution add work. With reload off, the two-template DictLoader control below measured warm structure lookup at 0.23 → 2.18 µs and a constant inherited fragment at 3.28 → 5.47 µs. These are small-operation costs on this machine. The measured page differences do not establish a further speedup.

```python
from statistics import median
from timeit import repeat
from kida import DictLoader, Environment

env = Environment(loader=DictLoader({
    "p": '{% extends "base" %}',
    "base": "{% block one %}old{% end %}",
}), auto_reload=False)
page = env.get_template("p")
for operation in (lambda: env.get_template_structure("p"), lambda: page.render_block("one")):
    print(operation(), median(repeat(operation, number=1000, repeat=5)) * 1000, "µs")
```

### Original reproductions

The comments show expected output on the follow-up. On the first batch, the full page displayed layout instead of page, the full-page typo cited the layout, and the last structure lookup returned one.

```python
from kida import DictLoader, Environment
from kida.exceptions import UndefinedError

sources = {
    "pages/p": '{% extends "layouts/base" %}{% block body %}{% include "./card" %}{% end %}',
    "layouts/base": "<main>{% block body %}{% end %}</main>",
    "pages/card": "page",
    "layouts/card": "layout",
}
env = Environment(loader=DictLoader(sources))
page = env.get_template("pages/p")
print(page.render(), page.render_block("body"))  # <main>page</main> page
sources["pages/p"] = '{% extends "layouts/base" %}{% block body %}{{ thing.titl }}{% end %}'
page = env.get_template("pages/p")
for render in (page.render, lambda **kw: page.render_block("body", **kw)):
    try:
        render(thing={"title": "Docs"})
    except UndefinedError as error:
        print(str(error).splitlines()[0])  # pages/p in both modes

sources = {"p": '{% extends "base" %}', "base": "{% block one %}old{% end %}"}
env = Environment(loader=DictLoader(sources))
print(env.get_template_structure("p").block_names)  # one
sources["base"] = "{% block two %}new{% end %}"
print(env.get_template("p").list_blocks())  # two
env.clear_cache()
print(env.get_template_structure("p").block_names)  # two
```

## Validation

`RAYON_NUM_THREADS=2 UV_OFFLINE=1 UV_FROZEN=1 make verify-stability` passed on both implementation checkpoints, including preflight, coverage, free-threaded safety checks and a no-dependency wheel install. The focused regression tests failed on the corresponding base behavior before correction. The measurements exclude application routing, Markdown conversion, disk bytecode startup, Linux performance and end-to-end build time.
