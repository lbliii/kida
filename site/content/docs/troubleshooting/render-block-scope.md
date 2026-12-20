---
title: render_block and Def Scope
description: Pass data to a fragment and reuse top-level definitions
draft: false
weight: 15
lang: en
type: doc
tags:
- troubleshooting
- render_block
- def
- blocks
keywords:
- render_block
- def scope
- blocks
- region
category: troubleshooting
---

# render_block and Def Scope

A block can call a top-level `{% def %}` in the same file. If the full page
works but the fragment raises `UndefinedError`, compare the arguments
to `render()` and `render_block()`. Each call gets its own data.

**Inherited blocks**: `render_block()` resolves blocks through the inheritance chain. You can render parent-only blocks (e.g. `sidebar` from a base template) on a descendant template. Child overrides still win. See [Inheritance — render_block](/docs/syntax/inheritance/#render_block-and-inherited-blocks).

## The Problem

Save this as `templates/page.html`.

```kida
{% def helper(label: str) %}<strong>{{ label }}</strong>{% end %}
{% block content %}{{ helper(label=name) }}{% end %}
```

`page.render(name="Soup")` works. A separate call to
`page.render_block("content")` leaves `name` undefined.

## Fix

Pass the value the block needs, even if you just rendered the page.

```python
from kida import Environment, FileSystemLoader

env = Environment(loader=FileSystemLoader("templates"))
page = env.get_template("page.html")
print(page.render_block("content", name="Soup"))
# <strong>Soup</strong>
```

If several templates need the same helper, move it to a shared file
and import it in each template.

```kida
{# _helpers.html #}
{% def helper(label: str) %}<strong>{{ label }}</strong>{% end %}
```

```kida
{# page.html #}
{% from "_helpers.html" import helper %}

{% block content %}
  {{ helper(label=name) }}
{% end %}
```

The same Python code works with either version of `page.html`.

## Regions: An Alternative

`{% region %}` blocks are compiled as part of the template and have access to defs and imports from the same file. If you need a parameterized block that uses defs, consider a region instead of splitting into a separate template:

```kida
{% from "_helpers.html" import helper %}

{% region sidebar(current_path="/") %}
  {{ helper(label=current_path) }}
{% end %}
```

Both `render_block("sidebar", ...)` and `{{ sidebar(...) }}` work, and the region body can call `helper()`. See [Functions — Regions](/docs/syntax/functions/#regions).

## When This Matters

- **Fragment rendering** — Chirp and similar frameworks use `render_block()` to return HTML fragments for htmx, SSE, etc.
- **Block caching** — Site-scoped block caching renders blocks individually via `render_block()`.

## See Also

- [Framework Integration](/docs/usage/framework-integration/) — Block rendering, introspection, adapters
- [Functions and macros](/docs/syntax/functions/) — `{% def %}` and `{% from %}`
- [Block caching](/docs/advanced/block-caching/) — Caching individual blocks
