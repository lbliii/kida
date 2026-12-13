---
title: Usage
description: Build typed components, render them across surfaces, and integrate Kida into Python applications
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
---

# Usage

Practical patterns for building and rendering Kida components in your applications.

:::{cards}
:columns: 2
:gap: medium

- [Components](/docs/usage/components/) {icon=layers description="Typed props, named slots, scoped state, and validation"}
- [Framework Integration](/docs/usage/framework-integration/) {icon=puzzle description="Bring Kida components to Python frameworks and static sites"}
- [Loading Templates](/docs/usage/loading-templates/) {icon=folder description="FileSystemLoader, DictLoader, search paths"}
- [Rendering Contexts](/docs/usage/rendering-contexts/) {icon=settings description="Passing variables, globals, nested contexts"}
- [Streaming](/docs/usage/streaming/) {icon=zap description="Chunked rendering, async streaming, framework integration"}
- [Escaping](/docs/usage/escaping/) {icon=shield description="HTML escaping, Markup class, safe filter"}
- [Error Handling](/docs/usage/error-handling/) {icon=warning description="Template errors, debugging, stack traces"}
- [Agent Message Protocol (AMP)](/docs/usage/amp/) {icon=network description="Structured AI agent output for multi-surface rendering"}
- [Agent Templates](/docs/usage/agent-templates/) {icon=sidebar description="Built-in templates for code review, PR summary, deploy preview, and more"}
:::

## Quick Reference

```python
from kida import Environment, FileSystemLoader

# Create environment
env = Environment(
    loader=FileSystemLoader("templates/"),
    autoescape=True,
)

# Load and render
template = env.get_template("page.html")
html = template.render(title="Hello", items=[1, 2, 3])

# Compile from string (not cached)
template = env.from_string("{{ name }}")
html = template.render(name="World")
```
