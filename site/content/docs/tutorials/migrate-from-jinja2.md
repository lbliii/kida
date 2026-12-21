---
title: "Migrate an existing Jinja2 project to Kida"
description: "Work through the changes to template syntax and rendering behavior when porting an existing application."
draft: false
weight: 10
lang: en
type: doc
tags:
- migration
- jinja2
- tutorial
keywords:
- migration
- jinja2
- switch
icon: arrow-right
nav_title: "Migrate from Jinja2"
---

# Migrate an existing Jinja2 project to Kida

Guide for rewriting Jinja2 templates in Kida syntax.

:::{note} Not a Drop-In Replacement
Kida is **not** compatible with Jinja2. Templates must be rewritten using Kida syntax. This guide helps you translate common patterns.
:::

## Port one macro

Suppose a cart badge reads **2**. Before moving the whole checkout, make sure
the badge still renders the same HTML. Run this with Jinja2 and Kida installed.

```python
from jinja2 import Template
from kida import Environment

old = Template("{% macro badge(n) %}<b>{{ n }}</b>{% endmacro %}{{ badge(2) }}")
new = Environment().from_string(
    "{% def badge(n) %}<b>{{ n }}</b>{% end %}{{ badge(2) }}"
)
assert old.render() == new.render() == "<b>2</b>"
```

The caller still passes `2`. Only the definition changed. Now try the
real cart. If the count drops to zero, [check where the loop assigns the total](https://lbliii.github.io/kida/docs/syntax/control-flow/#why-a-jinja2-loop-counter-resets).
If the badge vanishes after you move it to a file, [check the loader’s search path](https://lbliii.github.io/kida/docs/tutorials/refactor-safe-templates/#why-jinja2-cannot-find-a-template-in-the-same-folder).
When the HTML is right but the browser shows something else,
[follow the response to the browser](https://lbliii.github.io/lbliii/python-web-troubleshooting/).

## Prerequisites

- Python 3.14+
- Familiarity with Jinja2 template syntax

## Step 1: Install Kida

```bash
pip install kida-templates
```

## Step 2: Update Imports

**Before (Jinja2):**

```python
from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup
```

**After (Kida):**

```python
from kida import Environment, FileSystemLoader
from kida import Markup  # Built-in, no markupsafe
```

## Step 3: Update Environment Creation

**Before (Jinja2):**

```python
env = Environment(
    loader=FileSystemLoader('templates'),
    autoescape=select_autoescape(),
    extensions=['jinja2.ext.do'],
)
```

**After (Kida):**

```python
env = Environment(
    loader=FileSystemLoader('templates'),
    autoescape=True,
    cache_size=400,
    fragment_ttl=300.0,
)
```

Note: Kida does not use Jinja2-style extensions. For side effects, use `{% set _ = expr %}`.

## Step 4: Keep Matching Block Endings

No migration edit is required for matching explicit closers on constructs Kida
supports. The following Jinja source is valid in Kida unchanged:

```jinja2
{% if condition %}
    content
{% endif %}

{% for item in items %}
    {{ item }}
{% endfor %}

{% block content %}
    ...
{% endblock %}
```

Unified `{% end %}` remains canonical Kida style, so you may normalize the same
template later as an optional style cleanup:

```kida
{% if condition %}
    content
{% end %}

{% for item in items %}
    {{ item }}
{% end %}

{% block content %}
    ...
{% end %}
```

## Step 5: Update Custom Filters

**Before (Jinja2):**

```python
def format_money(value, currency='$'):
    return f'{currency}{value:,.2f}'

env.filters['money'] = format_money
```

**After (Kida):**

```python
def format_money(value, currency='$'):
    return f'{currency}{value:,.2f}'

env.add_filter('money', format_money)

# Or use the decorator
@env.filter()
def format_money(value, currency='$'):
    return f'{currency}{value:,.2f}'
```

## Step 6: Update Custom Tests

**Before (Jinja2):**

```python
def is_prime(n):
    return n > 1 and all(n % i for i in range(2, n))

env.tests['prime'] = is_prime
```

**After (Kida):**

```python
env.add_test('prime', is_prime)

# Or use the decorator
@env.test()
def is_prime(n):
    return n > 1 and all(n % i for i in range(2, n))
```

## API Mapping

| Jinja2 | Kida |
|--------|------|
| `Environment` | `Environment` |
| `FileSystemLoader` | `FileSystemLoader` |
| `DictLoader` | `DictLoader` |
| `Template.render()` | `Template.render()` |
| `Template.render_async()` | `Template.render_async()` |
| `Markup` (markupsafe) | `Markup` (built-in) |
| `env.filters[name] = func` | `env.add_filter(name, func)` |
| `env.tests[name] = func` | `env.add_test(name, func)` |
| `env.globals[name] = value` | `env.add_global(name, value)` |

## Syntax Translation

| Jinja2 | Kida |
|--------|------|
| `{% endif %}` | Accepted unchanged; `{% end %}` is the canonical alternative |
| `{% endfor %}` | Accepted unchanged; `{% end %}` is the canonical alternative |
| `{% endblock %}` | Accepted unchanged; `{% end %}` is the canonical alternative |
| `{% macro name(...) %}` | `{% def name(...) %}` (Kida has no `{% macro %}` keyword) |
| `{% endmacro %}` | `{% end %}` |
| `{{ x \| filter }}` | `{{ x \|> filter }}` (pipeline) |
| `{% if %}...{% elif %}...{% endif %}` | `{% match %}...{% case %}...{% end %}` |
| N/A | `{% cache key %}...{% end %}` |

### Audit assignments that cross an `if` block

Jinja2 lets an assignment inside `{% if %}` update the surrounding scope;
Kida keeps `{% set %}` block-scoped. `kida check` reports K-WARN-002 when it
can prove that such a binding is read after the block:

```jinja2
{% if user %}
  {% set greeting = "Hello " ~ user.name %}
{% endif %}
{{ greeting }}
```

Use `{% let greeting = ... %}` when the name is first introduced and should
be template-wide. Use `{% export greeting = ... %}` when updating an existing
template-wide binding. Assignments do not escape `{% for %}` in either engine;
an `if`-local assignment read later in the same iteration can still be reported
with loop-local restructuring advice. K-WARN-002 is advisory only because
control flow, shadowing, and dynamic values can make an automatic rewrite
unsound.

## New Features

After migrating, explore Kida-only features:

### Pipeline Operator

```kida
{{ title |> escape |> upper |> truncate(50) }}
```

### Pattern Matching

```kida
{% match status %}
{% case "active" %}
    ✓ Active
{% case "pending" %}
    ⏳ Pending
{% case _ %}
    Unknown
{% end %}
```

### Block Caching

```kida
{% cache "sidebar-" ~ user.id %}
    {{ render_sidebar(user) }}
{% end %}
```

## Verification

After migration, verify templates render correctly:

```python
from kida import Environment

env = Environment()
template = env.from_string("Hello, {{ name }}!")
result = template.render(name="World")
assert result == "Hello, World!"
print("✅ Migration successful!")
```

## Common Issues

### Markup Import

**Error**: `ImportError: cannot import name 'Markup' from 'markupsafe'`

**Fix**: Import from Kida:

```python
from kida import Markup  # Not from markupsafe
```

### Filter Registration

**Error**: `TypeError: 'FilterRegistry' object does not support item assignment`

**Fix**: Use `add_filter()`:

```python
env.add_filter('name', func)  # Not env.filters['name'] = func
```

### Block Endings

Matching explicit closers are accepted. If Kida reports a block-ending error,
check that the closer matches the open construct. Both of these are valid:

```kida
{% if x %}...{% endif %}
{% if x %}...{% end %}  {# canonical Kida style #}
```

Do not blanket-rewrite `endif`, `endfor`, or `endblock` during migration.

## See Also

- [[docs/tutorials/component-comparison|Kida Components vs Jinja2 Macros]] — Side-by-side component comparison
- [[docs/usage/components|Components Guide]] — Kida component patterns
- [[docs/syntax/control-flow|Control Flow]] — Pattern matching syntax
- [[docs/about/comparison|Comparison]] — Kida vs Jinja2
- [[docs/about/performance|Performance]] — Benchmark results
