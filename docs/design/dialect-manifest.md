# Kida dialect manifest

Status: design for the rest of [kida#395](https://github.com/lbliii/kida/issues/395).
`kida --version` and `kida --version --json` are implemented. `kida syntax`
is not. The syntax document is the API, and it has to be generated from
the parser tables or it will drift.

Companion: [chirp#1111](https://github.com/lbliii/chirp/issues/1111), which
embeds `dialect_id` and, once this exists, `dialect_digest`. Catalog
snippets already shipped in [kida#394](https://github.com/lbliii/kida/issues/394)
(kida#396). This document does not change `import` or `call`.

## What shipped

`kida --version` prints one line:

```text
kida 0.13.0 (dialect kida-1, Python 3.14.x, free-threaded)
```

`kida --version --json` prints `kida.version/1` with sorted keys:

```json
{
  "dialect_id": "kida-1",
  "free_threaded": true,
  "kida": "0.13.0",
  "python": "3.14.2",
  "schema": "kida.version/1"
}
```

`dialect_id` lives in `src/kida/_dialect.py`. Bump it only when the
language changes. There is no `dialect_digest` yet. Chirp must treat a
missing digest as `null` and not invent one.

`kida --version` still imports the package, and `kida.__version__` is
`importlib.metadata.version("kida-templates")`. A frozen bundle without
metadata fails at import. That is [kida#392](https://github.com/lbliii/kida/issues/392),
not this command. When #392 embeds a version constant, `--version` should
read it and keep this JSON shape.

## Syntax document

`kida syntax --json` writes `kida.syntax/1` to stdout. No timestamps, sorted
keys, UTF-8, trailing newline. `kida syntax --prompt` writes a cheat sheet
of at most 80 lines.

Generate both from the registries, in one module, so a new tag cannot
render without an entry:

| Source | What the document records |
| --- | --- |
| `_BLOCK_PARSERS` in `src/kida/parser/statements.py` | every tag name, the closer (`{% end %}` unless the parser method says otherwise), and a one-line argument shape |
| `JINJA2_TRAPS` and `TAG_SHAPE_TRAPS` in `src/kida/parser/errors.py` | the Jinja forms that are errors, including `include` plus keyword arguments (`K-PAR-007`), which #394 already distinguishes from `include … with` |
| filter, test, and global registries | name and signature |
| `ErrorCode` | code and the docs URL when one exists |

The CI test imports `_BLOCK_PARSERS` and the filter registry and fails if
a name is missing from the generated document. A hand-maintained list
will rot; do not add one.

`dialect_digest` is the sha256 of the canonical JSON (sorted keys, no
whitespace differences). `kida --version --json` gains the field in the
same change. `dialect_id` stays `kida-1` until a syntax change; the digest
changes when the document changes, including a new filter. Agents cache
on the digest. Humans talk about the id.

A snapshot of `kida syntax --json` is committed. Updating the snapshot
without updating the digest test fails. Updating both without a changelog
line fails review, not CI.

## Prompt sheet

`kida syntax --prompt` is generated from the same data, capped at 80
lines, and snapshotted. It leads with the traps that showed up in the
Sunwell run:

- `{% include "x.html", a=b %}` is not valid. Use `{% from "x.html" import name %}` and `{{ name(...) }}`. The catalog's `import` and `call` fields are the exact strings. The parser hint cannot know the `{% def %}` name; the catalog can.
- Closers are `{% end %}`, not `{% endif %}` / `{% endmacro %}`.
- There is no `namespace()`. Use `{% let %}`.

The sheet tells the agent to run `kida components <root> --json` for
`import` and `call`. It does not duplicate the catalog.

## Docs

`site/content/llms.txt` already names `kida --version --json`. Add
`kida syntax --json` and `--prompt` in the implementation PR.
`site/content/docs/reference/cli.md` gains a section. The scaffolded
Chirp `AGENTS.md` points at Chirp's agent-context command, which embeds
this digest, rather than at three separate Kida invocations.

## Not in this command

Kida does not depend on Milo. MCP exposure of the same JSON is the
adapter in [kida#173](https://github.com/lbliii/kida/issues/173), which
can shell out to `kida syntax --json` or import the generator. This CLI
stays argparse.
