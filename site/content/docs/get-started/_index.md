---
title: Get Started
description: Install Kida and render your first typed server-side component in pure Python
draft: false
weight: 10
lang: en
type: doc
tags:
- onboarding
- quickstart
keywords:
- getting started
- installation
- quickstart
- server-side components
- python components
- typed props
- named slots
- jinja2 alternative
category: onboarding
cascade:
  type: doc
icon: arrow-clockwise
---

# Get Started

## Install

```bash
pip install kida-templates
```

Requires Python 3.14 or later. See [[docs/get-started/installation|installation]] for alternative methods.

## Render a Typed Component

```python
from kida import Environment

env = Environment()
template = env.from_string("""
{% def badge(label: str) %}<strong>{{ label }}</strong>{% enddef %}
{{ badge("Ready") }}
""")
print(template.render().strip())
# Output: <strong>Ready</strong>
```

## Check the call before rendering

Save the two template lines in `templates/page.html`. Replace `badge("Ready")` with
`badge(lable="Ready")` and run `kida check templates/ --validate-calls`. The
checker reports the unknown argument and the missing `label`. Fix the spelling
and repeat the check. Test dynamic values during rendering as well.

## What's Next?

:::{cards}
:columns: 1-2-3
:gap: medium

- [Build Typed Components](/docs/usage/components/) {icon=layers badge="Start Here" description="Defs, slots, and static validation"}
  Catch bad component props before rendering with `kida check --validate-calls`.

- [Component Comparison](/docs/tutorials/component-comparison/) {icon=sidebar description="Kida components vs Jinja2 macros"}
  See how typed props, named slots, and validation change composition.

- [Quickstart](/docs/get-started/quickstart/) {icon=zap description="Complete walkthrough in 2 minutes"}
  Build and render your first file-based template.

- [First Project](/docs/get-started/first-project/) {icon=package description="Inheritance, filters, and multi-page rendering"}
  Build a mini email template system with shared layouts.

- [Coming from Jinja2](/docs/get-started/coming-from-jinja2/) {icon=arrow-right description="Quick syntax cheat sheet"}
  See what's familiar, what changes, and what Kida adds beyond Jinja2.

- [T-String Templates](/docs/get-started/tstring-templates/) {icon=code description="PEP 750 inline templates"}
  Use Python 3.14 t-strings for auto-escaped HTML snippets.

- [Syntax Guide](/docs/syntax/) {icon=code description="Variables, control flow, filters"}
  Learn the template language from basics to advanced.

- [Tutorials](/docs/tutorials/) {icon=book-open description="Step-by-step guides"}
  Flask, Django, Starlette integration and more.
:::

## Quick Links

- [[docs/reference/api|API Reference]] — Environment, Template, Loaders
- [[docs/usage/components|Components]] — Typed props, slots, and validation
- [[docs/syntax/filters|Filters]] — All built-in filters
- [[docs/about/comparison|vs Jinja2]] — Feature comparison
- [[docs/tutorials/migrate-from-jinja2|Full Migration Guide]] — Step-by-step with verification
