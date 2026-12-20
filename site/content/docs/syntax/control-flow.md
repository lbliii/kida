---
title: Control Flow
description: Conditionals, loops, and pattern matching in Kida templates
draft: false
weight: 20
lang: en
type: doc
tags:
- syntax
- control-flow
keywords:
- if
- for
- match
- conditionals
- loops
icon: git-branch
---

# Control Flow

## Conditionals

### if / elif / else

```kida
{% if user.is_admin %}
    <span class="badge">Admin</span>
{% elif user.is_moderator %}
    <span class="badge">Mod</span>
{% else %}
    <span class="badge">User</span>
{% end %}
```

Note: Unified `{% end %}` is canonical Kida style. Matching explicit closers
such as `{% endif %}` and `{% endfor %}` are also accepted.

### Inline Conditionals

```kida
{{ "Active" if is_active else "Inactive" }}
```

### Boolean Operators

```kida
{% if user and user.is_active %}
{% if not disabled %}
{% if a or b %}
{% if (a and b) or c %}
```

### Comparison Operators

```kida
{% if count > 0 %}
{% if status == "active" %}
{% if value in allowed_values %}
{% if item is defined %}
```

## Loops

### for Loop

```kida
{% for item in items %}
    <li>{{ item.name }}</li>
{% end %}
```

### Loop with else

The `else` block runs when the sequence is empty:

```kida
{% for item in items %}
    <li>{{ item.name }}</li>
{% else %}
    <li>No items found</li>
{% end %}
```

### Loop Context

Access loop state via the `loop` variable:

```kida
{% for item in items %}
    {{ loop.index }}      {# 1-based index #}
    {{ loop.index0 }}     {# 0-based index #}
    {{ loop.first }}      {# True on first iteration #}
    {{ loop.last }}       {# True on last iteration #}
    {{ loop.length }}     {# Total items #}
    {{ loop.revindex }}   {# Reverse index (1-based) #}
    {{ loop.revindex0 }}  {# Reverse index (0-based) #}
{% end %}
```

### Unpacking

```kida
{% for key, value in data.items() %}
    {{ key }}: {{ value }}
{% end %}

{% for x, y, z in coordinates %}
    Point: ({{ x }}, {{ y }}, {{ z }})
{% end %}
```

### Filtering Items

```kida
{% for user in users if user.is_active %}
    {{ user.name }}
{% end %}
```

## Pattern Matching

Kida adds `{% match %}` for cleaner branching:

```kida
{% match status %}
{% case "active" %}
    ✓ Active
{% case "pending" %}
    ⏳ Pending
{% case "error" %}
    ✗ Error: {{ error_message }}
{% case _ %}
    Unknown status
{% end %}
```

### Match with Guards

```kida
{% match user %}
{% case {"role": "admin"} %}
    Full access
{% case {"role": "user", "verified": true} %}
    Standard access
{% case _ %}
    Limited access
{% end %}
```

## Variables

Kida has three scoping keywords. Understanding the difference is critical when migrating
from Jinja2.

### let

Template-wide variable — visible everywhere after assignment:

```kida
{% let name = "Alice" %}
{% let items = [1, 2, 3] %}
{% let total = price * quantity %}
{{ name }}  → Alice
```

This is the closest equivalent to Jinja2's `{% set %}`.

### set

Block-scoped variable — **does not leak** out of `{% if %}`, `{% for %}`, or other blocks:

```kida
{% let x = "outer" %}
{% if true %}
    {% set x = "inner" %}
    {{ x }}  → inner
{% end %}
{{ x }}  → outer   {# set did not modify the outer variable #}
```

> **Coming from Jinja2?** Jinja2 `if` branches do not introduce a scope, so `set`
> inside an `if` modifies the surrounding variable. Jinja2 `for` loops do have a
> local assignment scope. Kida makes `set` block-scoped in both constructs. Use
> `let` for template-wide variables or `export` to push values out of blocks.

### export / promote

Promotes a variable to the template (outermost) scope — it escapes all nested blocks,
not just the immediate parent:

```kida
{% let total = 0 %}
{% for item in items %}
    {% export total = total + item.price %}
{% end %}
{{ total }}  → sum of all prices
```

`promote` is an alias for `export` — use whichever reads better:

```kida
{% for item in items %}
    {% promote first_item ??= item %}
{% end %}
{{ first_item }}  → first item in the list
```

This replaces Jinja2's `namespace()` pattern for accumulating values inside loops.

> **Note:** `export` / `promote` always writes to the template scope, even from deeply
> nested blocks. An `export` inside an `if` inside a `for` will escape both.

### Nullish Assignment (??=)

Use `??=` to assign only when a variable is undefined or None. Works with all three
scoping keywords:

```kida
{# Set defaults without overwriting existing values #}
{% let title ??= "Untitled" %}
{% let show_sidebar ??= true %}

{# In loops — capture only the first value #}
{% for item in items %}
    {% promote winner ??= item %}
{% end %}
{{ winner }}  → first item (??= is a no-op after that)

{# With context variables — respect what the caller passed #}
{% let page_class ??= "default" %}
```

`??=` checks for both undefined and `None`. It does **not** treat falsy values
like `0`, `""`, or `False` as missing — only `None` and truly undefined variables.

## Whitespace Control

Trim whitespace with `-`:

```kida
{%- if true -%}
    trimmed
{%- end -%}
```

- `{%-` trims whitespace before the tag
- `-%}` trims whitespace after the tag
- `{{-` trims whitespace before the expression
- `-}}` trims whitespace after the expression

### Whitespace Trim vs Negative Numbers

The `-` modifier must appear **immediately** after the delimiter with no space.
A space before `-` makes it a unary minus (negative number):

```kida
{{-5}}     {# Whitespace trim + outputs 5 #}
{{ -5 }}   {# Outputs -5 (negative number) #}
{{ - 5 }}  {# Also outputs -5 #}
```

When outputting a negative literal, always include a space after `{{`:

```kida
{# Correct — negative number #}
{{ -5 }}

{# Surprising — trims whitespace and outputs 5, not -5 #}
{{-5}}
```

The same applies to block tags:

```kida
{%- set x = -5 %}   {# Trims whitespace, assigns -5 #}
{% set x = -5 %}     {# No trim, assigns -5 #}
```

## See Also

- [[docs/syntax/variables|Variables]] — Output expressions
- [[docs/syntax/filters|Filters]] — Transform values
- [[docs/syntax/functions|Functions]] — Reusable template functions

## Why a Jinja2 loop counter resets

If you only need row numbers, use `{{ loop.index }}`. If you want a total after the loop, Jinja’s local assignments won’t preserve the count outside it. For `items = [True, False, True]`, the following renders 2.

```jinja2
{% set ns = namespace(n=0) %}
{% for ok in items %}
  {% if ok %}{% set ns.n = ns.n + 1 %}{% endif %}
{% endfor %}
{{ ns.n }}
```

[Jinja’s namespace object](https://jinja.palletsprojects.com/en/stable/templates/#assignments) keeps the value across loop iterations. For a simple count, you can also compute the total in Python.

If you’re porting a template to [Kida](./), use `export` to assign to the outer template scope.

```kida
{% let n = 0 %}
{% for ok in items %}
  {% if ok %}{% export n = n + 1 %}{% end %}
{% end %}
{{ n }}
```

Both versions return 2. Pick the syntax for the engine you already use.
