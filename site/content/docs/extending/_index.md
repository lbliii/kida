---
title: Extending
description: Extend Kida with custom filters, tests, globals, and loaders
draft: false
weight: 50
lang: en
type: doc
tags:
- extending
keywords:
- extending
- custom
- filters
- tests
- loaders
category: extending
cascade:
  type: doc
icon: starburst
---

# Extending

Extend Kida with custom functionality.

:::{cards}
:columns: 2
:gap: medium

- [Custom Filters](/docs/extending/custom-filters/) {icon=filter description="Transform values with `| filter`"}
  Add domain-specific value transformations.

- [Custom Tests](/docs/extending/custom-tests/) {icon=check-circle description="Create `is test` predicates"}
  Build boolean tests for conditionals.

- [Custom Globals](/docs/extending/custom-globals/) {icon=globe description="Add global functions and variables"}
  Make utilities available everywhere.

- [Custom Loaders](/docs/extending/custom-loaders/) {icon=folder description="Load from databases, APIs, etc."}
  Build custom template sources.

- [Extensions](/docs/extending/extensions/) {icon=puzzle description="Build custom template tags"}
  Create new AST nodes with compilation dispatch.
:::

## Quick Reference

```python
from kida import Environment

env = Environment()

# Custom filter
@env.filter()
def double(value):
    return value * 2

# Custom test
@env.test()
def even(value):
    return value % 2 == 0

# Custom global
env.add_global("site_name", "My Site")

# Use in templates
# {{ count | double }}
# {% if count is even %}
# {{ site_name }}
```
