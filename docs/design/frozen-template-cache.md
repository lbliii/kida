# Frozen bundles and the bytecode cache

Status: design for [kida#392](https://github.com/lbliii/kida/issues/392).
Not implemented. Checked against current `main`: not already fixed.

`BytecodeCache.__init__` in `src/kida/bytecode_cache.py` still calls
`directory.mkdir(parents=True, exist_ok=True)` with no error handling.
`Environment` auto-creates that directory beside an absolute
`FileSystemLoader` path. In a signed `.app` that write breaks the seal,
and on a read-only bundle it raises during environment construction.

`kida.__version__` is still `importlib.metadata.version("kida-templates")`
(`src/kida/__init__.py`). The cache ABI tag uses the same metadata and
falls back to `"unknown"`, so a cache built with a real version never
matches a runtime that has no metadata. Chirp's build currently passes
`--copy-metadata kida-templates` to paper over this.

`PackageLoader` walks `importlib.resources` and treats a missing tree as
an empty template list. A frozen app that forgot to collect data files
renders nothing instead of failing.

## Contract

One layout, used by Chirp's desktop build and by Pounce's banner
templates:

| Path | Writable | Contents |
| --- | --- | --- |
| bundle templates | no | source, for error excerpts |
| bundle precompiled cache | no | optional, produced by [aot-precompile.md](aot-precompile.md) |
| user cache | yes | `~/Library/Caches/<app>/kida` on macOS, the usual XDG cache dir elsewhere |

When `sys.frozen` is set, or the directory next to the templates is not
writable:

- do not create a cache beside the sources
- do not raise from cache setup
- use the user cache if it can be created
- otherwise keep an in-memory cache and log one debug line

A read-only directory in a unit test (chmod, not a full PyInstaller run)
must construct an `Environment` and render. The test asserts the source
tree's mtimes are unchanged.

## Version tag

Embed `kida.__version__` as a constant generated at build time, and use
it for the ABI tag. Metadata remains a fallback for editable checkouts,
not the other way around. A test builds a tag with metadata hidden
(`unittest.mock` on `importlib.metadata.version`) and asserts it equals
the tag built with metadata present.

`kida --version` already reports `__version__`. Once the constant exists,
the CLI and the cache tag agree in a frozen process. The JSON shape in
[dialect-manifest.md](dialect-manifest.md) does not change.

## PackageLoader

If the package imports and the resource root has no templates, raise
`TemplateNotFoundError` (or the loader's existing not-found error) whose
message includes "frozen" when `sys.frozen` is set. An empty list is the
wrong signal. A package that legitimately has no templates can opt out
with an explicit flag; the default is to fail loud.

## PyInstaller

Ship a hook via the `pyinstaller40` `hook-dirs` entry point that collects
Kida's template data and does not require `--copy-metadata` or
`--collect-data` in the app's spec. The Linux CI test builds a minimal
`--onedir` app, renders through `FileSystemLoader` and `PackageLoader`,
chmods the bundle read-only, runs it, and asserts the output and an
unchanged tree.

Document the layout in a short "Kida in frozen apps" page. Pounce's
banner templates (`pounce/templates/*.kida`) follow the same layout; they
do not get a second cache policy.

## Not in this issue

Ahead-of-time compilation is [kida#393](https://github.com/lbliii/kida/issues/393).
This issue only has to avoid writing inside the bundle and to find
templates. A precompiled cache is an optional faster path on top.
