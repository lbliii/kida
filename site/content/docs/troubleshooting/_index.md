---
title: Troubleshooting
description: Common errors and how to fix them
draft: false
weight: 70
lang: en
type: doc
tags:
- troubleshooting
keywords:
- troubleshooting
- errors
- debugging
category: troubleshooting
cascade:
  type: doc
icon: alert-triangle
---

# Troubleshooting

Common errors and solutions.

:::{cards}
:columns: 2
:gap: medium

- [Undefined Variable](/docs/troubleshooting/undefined-variable/) {icon=warning description="UndefinedError debugging"}
  Variable not found or None handling.

- [Template Not Found](/docs/troubleshooting/template-not-found/) {icon=file description="TemplateNotFoundError debugging"}
  Template loading and path issues.

- [Circular Imports](/docs/troubleshooting/circular-imports/) {icon=git-branch description="K-TPL-003 — Circular macro import"}
  {% from %} must not import self or create cycles.

- [render_block and Def Scope](/docs/troubleshooting/render-block-scope/) {icon=layers description="Blocks don't inherit defs"}
  Split defs into a separate file when using render_block.
:::
