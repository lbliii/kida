---
title: Framework Integration
description: Block rendering, introspection, and composition APIs for Chirp, Bengal, and custom adapters
draft: false
weight: 22
lang: en
type: doc
tags:
- usage
- framework
- blocks
- introspection
- regions
keywords:
- framework
- render_block
- render_with_blocks
- template_metadata
- regions
- composition
- adapter
icon: puzzle
---

# Framework Integration

Adding Kida to an app? [Start with your framework](/docs/tutorials/).
If you’re writing an adapter, choose the response first. Use `render()`
for a whole page and `render_block()` for a fragment such as a search
result list. HTMX and Turbo can replace that list without reloading the page.

## Overview

| API | Purpose |
|-----|---------|
| `render_block(name, **ctx)` | Render a single block — HTMX partials, cached nav |
| `render_with_blocks(overrides, **ctx)` | Compose layout with pre-rendered HTML in blocks |
| `list_blocks()` | Discover block names for validation |
| `template_metadata()` | Full analysis — blocks, extends, dependencies |
| `validate_block_exists()` | Check block exists before `render_block` |
| `get_structure()` | Lightweight manifest for composition planning |

## Block Rendering

### render_block

Render a single block from a template. Supports inherited blocks: when the template extends a parent, you can render parent-only blocks by name (e.g. `render_block("sidebar")` on a child that extends a base defining `sidebar`).

```python
template = env.get_template("page.html")

# Render content block (HTMX partial response)
html = template.render_block("content", title="Hello", items=items)

# Render parent-only block from descendant
html = template.render_block("sidebar", site=site)
```

**Raises** `KeyError` if the block does not exist in the template or any parent.

### render_with_blocks

Render a template with pre-rendered HTML injected into blocks. Enables programmatic layout composition without `{% extends %}` in the template source.

```python
layout = env.get_template("_layout.html")
inner_html = "<h1>Hello</h1><p>Content here.</p>"

# Inject inner_html as the "content" block
html = layout.render_with_blocks({"content": inner_html}, title="Page Title")
```

Each key in `block_overrides` names a block; the value is a pre-rendered HTML string that replaces that block's default content.

### list_blocks

List all blocks available for `render_block()`, including inherited blocks.

```python
blocks = template.list_blocks()
# ['title', 'nav', 'content', 'footer']
```

## Introspection

### template_metadata

Get full template analysis including inheritance info, block metadata, and dependencies. Returns `None` if AST was not preserved (`preserve_ast=False` or loaded from bytecode cache without source).

```python
meta = template.template_metadata()
if meta:
    print(meta.extends)              # Parent template name
    print(list(meta.blocks.keys()))  # Block names
    print(meta.all_dependencies())   # Context paths accessed
```

### block_metadata

Get per-block analysis: purity, cache scope, inferred role.

```python
blocks = template.block_metadata()
nav = blocks.get("nav")
if nav and nav.cache_scope == "site":
    # Safe to cache nav across all pages
    html = cache.get_or_render("nav", ...)
```

### validate_context

Check a context dict for missing variables before rendering.

```python
missing = template.validate_context(user_context)
if missing:
    raise ValueError(f"Missing template variables: {missing}")
```

## Composition Module

The `kida.composition` module provides validation helpers for frameworks:

```python
from kida import Environment, FileSystemLoader
from kida.composition import validate_block_exists, get_structure

env = Environment(loader=FileSystemLoader("templates/"))
```

### validate_block_exists

Check if a block exists before calling `render_block`:

```python
if validate_block_exists(env, "skills/page.html", "page_content"):
    html = env.get_template("skills/page.html").render_block("page_content", ...)
else:
    # Handle missing block
    ...
```

Returns `False` if the template is not found or the block is missing.

### get_structure

Get a lightweight structure manifest (block names, extends parent, dependencies). Cached by Environment for reuse.

```python
struct = get_structure(env, "page.html")
if struct and "page_root" in struct.block_names:
    # Template has page_root block — suitable for layout composition
    ...
```

### block_role_for_framework

Classify block metadata into framework-relevant roles (`"fragment"`, `"page_root"`, or `None`). Useful for frameworks that need to distinguish content blocks from layout roots.

```python
from kida.composition import block_role_for_framework

meta = template.template_metadata()
for name, block in meta.blocks.items():
    role = block_role_for_framework(block)
    if role == "fragment":
        # Suitable for HTMX partial
        ...
```

## Adapter Pattern

A minimal template adapter wraps Kida's APIs:

```python
from kida import Environment
from typing import Any

class KidaAdapter:
    """TemplateAdapter implementation using Kida's block/layout APIs."""

    def __init__(self, env: Environment) -> None:
        self._env = env

    def render_template(self, template: str, context: dict[str, Any]) -> str:
        return self._env.get_template(template).render(context)

    def render_block(self, template: str, block: str, context: dict[str, Any]) -> str:
        return self._env.get_template(template).render_block(block, context)

    def compose_layout(
        self,
        template: str,
        block_overrides: dict[str, str],
        context: dict[str, Any],
    ) -> str:
        return self._env.get_template(template).render_with_blocks(
            block_overrides, **context
        )

    def template_metadata(self, template: str) -> object | None:
        from kida.environment.exceptions import (
            TemplateNotFoundError,
            TemplateSyntaxError,
        )
        try:
            return self._env.get_template(template).template_metadata()
        except (TemplateNotFoundError, TemplateSyntaxError):
            return None
```

[Chirp](https://github.com/lbliii/chirp) uses this pattern in `KidaAdapter`.

## Framework Error Views

Frameworks should render Kida diagnostics from structured exception data, not by
scraping `str(exc)` or terminal-oriented `format_compact()` output.

```python
from kida import TemplateError, UndefinedError

try:
    html = template.render(context)
except UndefinedError as exc:
    diagnostic = exc.to_diagnostic()
    html = diagnostic.format_html_page()
except TemplateError as exc:
    html = f"<pre>{exc.format_compact()}</pre>"
```

For `UndefinedError`, the diagnostic payload includes the error code, kind,
missing name, template location, source snippet, ordered hints, documentation
URL, template stack, and component stack. The built-in HTML and Markdown
renderers escape source text and names at the final surface. If a framework
builds its own page, it should keep the Kida template location as authoritative
and collapse generated Python traceback frames by default.

## Case Studies

### Legacy Integration: Bengal (Static Site Generator)

- **Full render** — `render()` for page output
- **Bytecode cache** — Persistent `.bengal/cache/kida/` for cold-start
- **Fragment cache** — `{% cache %}` with site-scoped TTL
- **Analysis** — `block_metadata()`, `is_cacheable()` for incremental builds

### Chirp (Web Framework)

- **Full render** — `render()` for full-page responses
- **Block render** — `render_block()` for HTMX fragments, partial updates
- **Layout composition** — `render_with_blocks()` for programmatic layout assembly
- **Streaming** — `render_stream()`, `render_stream_async()` for chunked HTTP
- **Introspection** — `template_metadata()` for composition planning, `validate_block_exists()` before `render_block`
- **Retained tree** — `template.optimized_ast` when a check needs the compiler's tree. `template_metadata()` stays the stable summary. Adapters that still read `_optimized_ast` keep working
- **Literal block modifiers** — `BlockMetadata.modifiers` for framework-owned enhancement, fallback, and transport declarations
- **Adapter** — `KidaAdapter` implements Chirp's `TemplateAdapter` interface

**AST-driven OOB discovery**: Chirp uses `template_metadata()` to discover OOB regions
at build time — it never hard-codes which blocks to render. `build_layout_contract()`
calls `meta.regions()` (or filters `meta.blocks` by `*_oob` suffix), extracts
`cache_scope` and `depends_on` from each block's `BlockMetadata`, and builds a
`LayoutContract` cached per template. On boosted navigation, Chirp renders the
page fragment plus the OOB regions as `hx-swap-oob` updates. See [Chirp's Kida
Integration](https://lbliii.github.io/chirp/docs/build-apps/html-fragments/kida-integration/)
for the full flow.

Kida validates only the generic modifier contract: unique names and literal
scalar values. Chirp or another framework owns the supported modifier names,
allowed value vocabulary, and any response behavior derived from them. Reading
metadata alone does not change Kida rendering or cache identity.

### Chirp + Regions: Step-by-Step

1. **Define regions in layout templates** — Use `{% region %}` for blocks that should update out-of-band (sidebar, breadcrumbs, title):

   ```kida
   {% region sidebar_oob(current_path="/") %}
     <nav>{{ current_path }}</nav>
   {% end %}
   ```

2. **Discover at build time** — Chirp calls `meta = template.template_metadata()` and `meta.regions()` to get region blocks. Each has `region_params`, `depends_on`, and `cache_scope`.

3. **Render on navigation** — For HTMX boosted requests, Chirp renders the main content block plus each OOB region via `render_block()`, passing the region's params from the request context.

4. **No hard-coding** — The layout contract is built from AST analysis. Add or remove regions in templates; Chirp adapts automatically.

See [Regions](/docs/syntax/functions/#regions) for syntax and [Chirp Kida Integration](https://lbliii.github.io/chirp/docs/build-apps/html-fragments/kida-integration/) for the full Chirp flow.

## See Also

- [Inheritance](/docs/syntax/inheritance/) — `render_block` with `{% extends %}`
- [Regions](/docs/syntax/functions/#regions) — Parameterized blocks for OOB and fragments
- [Static Analysis](/docs/advanced/analysis/) — Full introspection API
- [render_block and Def Scope](/docs/troubleshooting/render-block-scope/) — Def scope in blocks
