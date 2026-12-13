---
title: Syntax
description: Kida template language syntax for HTML templates, inheritance, filters, and control flow
draft: false
weight: 20
lang: en
type: doc
tags:
- syntax
- templates
keywords:
- syntax
- variables
- control flow
- filters
- template inheritance
- html templates
category: syntax
cascade:
  type: doc
icon: code
---

# Syntax

Kida's template syntax for expressions, control flow, inheritance, filters, and
composition.

## Quick Reference

| Element | Syntax | Example |
|---------|--------|---------|
| Output | `{{ expr }}` | `{{ user.name }}` |
| Tags | `{% tag %}` | `{% if %}`, `{% for %}` |
| Canonical block end | `{% end %}` | Matching explicit closers are also accepted |
| Comments | `{# text #}` | `{# TODO #}` |
| Filters | `\| filter` | `{{ name \| upper }}` |
| Pipeline | `\|> filter` | `{{ x \|> a \|> b }}` |
| Safe pipeline | `?\|> filter` | `{{ x ?\|> a ?\|> b }}` |
| Optional filter | `?\| filter` | `{{ x ?\| upper }}` |
| Nullish assign | `??=` | `{% let x ??= "default" %}` |

## Syntax Guide

:::{cards}
:columns: 2
:gap: medium

- [Variables](/docs/syntax/variables/) {icon=code description="Output expressions and access patterns"}
  `{{ name }}`, `{{ user.email }}`, `{{ items[0] }}`

- [Control Flow](/docs/syntax/control-flow/) {icon=git-branch description="Conditionals, loops, and pattern matching"}
  `{% if %}`, `{% for %}`, `{% match %}`

- [Filters](/docs/syntax/filters/) {icon=filter description="Transform values in expressions"}
  `{{ name | upper }}`, `{{ items | join(', ') }}`

- [Functions](/docs/syntax/functions/) {icon=function description="Define reusable template functions and regions"}
  `{% def %}`, `{% region %}`, `{% yield %}`, `{% call %}`

- [Inheritance](/docs/syntax/inheritance/) {icon=layers description="Extend and override base templates"}
  `{% extends %}`, `{% block %}`

- [Includes](/docs/syntax/includes/) {icon=file description="Include partials and components"}
  `{% include %}`, context passing

- [Caching](/docs/syntax/caching/) {icon=database description="Block-level output caching"}
  `{% cache key %}...{% end %}`

- [Async](/docs/syntax/async/) {icon=arrow-clockwise description="Async iteration and await"}
  `async for`, `await`, async templates
:::

## Key Features

- **Canonical unified `{% end %}`** — Clean, consistent block endings; matching
  explicit closers remain valid
- **Pattern matching** — `{% match status %}{% case "active" %}...{% end %}`
- **Pipeline operator** — `{{ title |> escape |> upper |> truncate(50) }}`
- **Safe pipeline** — `{{ user?.name ?|> upper ?? "Anonymous" }}` — None-propagating
- **Nullish assignment** — `{% let title ??= "Untitled" %}` — set only if undefined/None
- **Built-in caching** — `{% cache "sidebar" %}...{% end %}`
