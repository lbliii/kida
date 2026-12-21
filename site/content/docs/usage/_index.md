---
title: "Use Kida templates from Python"
description: "Load a file, pass values to a render, reuse markup and handle exceptions in an application."
draft: false
weight: 30
lang: en
type: doc
tags:
- usage
keywords:
- usage
- components
- typed props
- named slots
- rendering
- contexts
- streaming templates
- framework integration
category: usage
cascade:
  type: doc
icon: terminal
nav_title: "Usage"
---

# Use Kida templates from Python

[Load a file](/docs/usage/loading-templates/) and
[pass data to it](/docs/usage/rendering-contexts/). For a complete script,
[render a menu](/docs/get-started/quickstart/).

- **Reuse markup.** [Define a component](/docs/usage/components/),
  [share settings between nested components](/docs/usage/provide-consume/)
  or [translate messages](/docs/usage/i18n/).
- **Serve a response.** [Connect a framework](/docs/usage/framework-integration/),
  [stream output](/docs/usage/streaming/) or [render for the terminal](/docs/usage/terminal-rendering/).
- **Handle unexpected input.** [Escape text](/docs/usage/escaping/),
  [diagnose errors](/docs/usage/error-handling/) and [show a fallback](/docs/usage/error-boundaries/).
- **Write reports.** [Publish a GitHub summary](/docs/usage/github-action/),
  [format agent messages](/docs/usage/amp/) or [use a built-in report template](/docs/usage/agent-templates/).

## Quick Reference

```python
from kida import Environment, FileSystemLoader

env = Environment(loader=FileSystemLoader("templates"))
row = env.from_string("<li>{{ name }}</li>")
print(row.render(name="Fish & Chips"))
```

For a file, replace `env.from_string(...)` with
`env.get_template("row.html")` and put the same markup in
`templates/row.html`. Keep the environment so later calls to
`get_template()` can use its cache. `from_string()` skips that cache.
