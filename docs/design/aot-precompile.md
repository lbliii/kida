# Ahead-of-time template cache

Status: implemented for [kida#393](https://github.com/lbliii/kida/issues/393).
`Environment.precompile` and `kida compile` write a sorted
`kida.precompile/1` manifest with no timestamps. `BytecodeCache(directory, readonly=True)`
loads that manifest when `auto_reload=False` and does not hash source.
A missing entry or ABI mismatch raises `PrecompiledCacheError` unless
`on_mismatch="recompile"`. The ABI tag includes a free-threaded `t`
marker (`py314` versus `py314t`). A trial on this Mac with CPython 3.14.8
and CPython 3.14.8 free-threaded compiled the same template and produced
marshal images of equal length that differed by two type tags (short ASCII
versus interned short ASCII). The loaded code objects compared equal, and
the marker stays anyway: a cross-build cache hit is a worse failure than a
recompile. `--omit-sources` is not implemented;
sources stay in the bundle so error excerpts keep working. Follow-up.

Depends on the read-only layout in
[frozen-template-cache.md](frozen-template-cache.md). Do not land a
precompiled cache that `Environment` then tries to mkdir beside the
sources.

## API

```text
Environment.precompile(names=None, *, cache: BytecodeCache | Path) -> PrecompileReport
kida compile <root> [<root>...] --out DIR
```

`precompile` compiles every template reachable from the loader, or
`names` when given. Includes, extends, and imports are part of
"reachable". A syntax error is a row in the report, not an aborted
directory with a half-written file. The report is the CLI's JSON output
and the Python return value.

`BytecodeCache(directory, *, readonly=True)` loads and never writes.
With `auto_reload=False` and a manifest, it loads by
`(template name, abi tag)` and does not hash the source. A missing
manifest entry, or an ABI mismatch, raises a named error. A kw-only
`on_mismatch="error" | "recompile"` defaults to `"error"` for readonly
and is ignored for a writable cache. Silent fallback is how a stale
desktop bundle would ship the wrong page.

The manifest is JSON, sorted, no timestamps:

```json
{
  "schema": "kida.precompile/1",
  "abi": "py314t_kida0.13.0_ast2_warn1",
  "templates": [{"name": "index.html", "source_hash": "..."}]
}
```

The ABI tag gains a free-threaded marker (`t` or no `t`). Code objects
from 3.14 and 3.14t are not interchangeable for this cache even if a
trial shows they marshal the same: the marker costs nothing and a wrong
hit would be worse than a recompile. Record that decision in the
implementation PR after one experiment that compares
`marshal.dumps(code)` for the same template on both builds. If they
match, keep the marker anyway so a future compiler change has a place
to differ.

Sources stay in the bundle by default so error excerpts still work.
`--omit-sources` is a documented size tradeoff, off by default, and the
error path must say the excerpt was omitted rather than showing an empty
snippet.

Output is a function of source bytes, Kida version, Python version, and
the free-threaded bit. The test compiles twice and compares the
directory byte for byte.

## Chirp

Chirp is the one that knows the runtime `Environment`: loaders, component
dirs, filters, globals, `static_context`. `chirp desktop build` calls
`precompile` on that environment, puts the directory in the bundle, and
sets `readonly=True` and `auto_reload=False` when `sys.frozen`. A route
whose template is absent from the manifest fails the build. That check
belongs in Chirp, next to `chirp check`, not in `kida compile`.

Pounce banner templates can be compiled into the same kind of directory.
They do not need a second CLI.

## Proof

- Fixture tree: include, extend, a `{% def %}` component, a name that
  normalizes (`./a.html` versus `a.html`). Report and manifest cover
  each.
- Readonly cache: first render does not call the compiler and does not
  create or modify a file. Use a write-counting wrapper or a read-only
  directory.
- ABI mismatch raises.
- Rendered output equals a fresh compile for the existing differential
  corpus (closed kida#274).
- One benchmark on 3.14t: cold first render, lazy disk cache, and
  readonly precompiled, for a tree the size of a real Chirp app's
  templates. Publish the numbers in the PR as measurements. Do not put
  them in the README as a claim.

[kida#167](https://github.com/lbliii/kida/issues/167) stays the cold-start
epic. This is a build-time slice. [kida#386](https://github.com/lbliii/kida/issues/386)
(import trimming) does not overlap the files above except
`Environment` construction, which both will touch: land the cache
fallback from #392 before this, so `precompile` is not rebasing onto a
constructor that still mkdir's inside the bundle.
