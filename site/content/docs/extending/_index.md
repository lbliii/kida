---
title: "Extend Kida with filters, tests, globals and loaders"
description: "Choose the extension point that changes how a template loads, transforms a value or evaluates a condition."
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
nav_title: "Extending"
---

# Extend Kida with filters, tests, globals and loaders

Extend Kida with custom functionality.

:::{cards}
:columns: 2
:gap: medium

:::{card} Custom Filters
:icon: filter
:link: /docs/extending/custom-filters/
:description: Transform values with `| filter`
Add domain-specific value transformations.
:::{/card}

:::{card} Custom Tests
:icon: check-circle
:link: /docs/extending/custom-tests/
:description: Create `is test` predicates
Build boolean tests for conditionals.
:::{/card}

:::{card} Custom Globals
:icon: globe
:link: /docs/extending/custom-globals/
:description: Add global functions and variables
Make utilities available everywhere.
:::{/card}

:::{card} Custom Loaders
:icon: folder
:link: /docs/extending/custom-loaders/
:description: Load from databases, APIs, etc.
Build custom template sources.
:::{/card}

:::{card} Extensions
:icon: puzzle
:link: /docs/extending/extensions/
:description: Build custom template tags
Create new AST nodes with compilation dispatch.
:::{/card}

:::{/cards}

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
