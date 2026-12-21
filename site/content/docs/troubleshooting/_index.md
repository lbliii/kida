---
title: "Troubleshoot Kida template errors"
description: "Choose a fix for a missing template, an undefined value or a circular macro import."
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
nav_title: "Troubleshooting"
---

# Troubleshoot Kida template errors

Start with the error you see or [look up its code](/docs/errors/).

:::{cards}
:columns: 2
:gap: medium

:::{card} Undefined Variable
:icon: warning
:link: /docs/troubleshooting/undefined-variable/
:description: UndefinedError debugging
Variable not found or None handling.
:::{/card}

:::{card} Template Not Found
:icon: file
:link: /docs/troubleshooting/template-not-found/
:description: TemplateNotFoundError debugging
Template loading and path issues.
:::{/card}

:::{card} Circular Imports
:icon: git-branch
:link: /docs/troubleshooting/circular-imports/
:description: K-TPL-003 — Circular macro import
{% from %} must not import self or create cycles.
:::{/card}

:::{card} render_block and Def Scope
:icon: layers
:link: /docs/troubleshooting/render-block-scope/
:description: A fragment fails after a successful page render
Check the arguments passed to `render_block()`.
:::{/card}

:::{/cards}
