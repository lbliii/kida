---
title: Tutorials
description: Step-by-step guides for Jinja2 migration, framework integration, and common Kida workflows
draft: false
weight: 40
lang: en
type: doc
tags:
- tutorials
keywords:
- tutorials
- guides
- migration
- jinja2 migration
- python template engine
category: tutorials
cascade:
  type: doc
icon: notepad
---

# Tutorials

Start with the framework you already use, or follow a migration and workflow
guide below. Every framework quickstart targets Python 3.14+ and reaches a
typed component plus fragment response in about ten minutes.

:::{cards}
:columns: 1
:gap: medium

- [Flask Integration](/docs/tutorials/flask-integration/) {icon=globe badge="10 minutes" description="Add a typed component to Flask"}
  Build a form and a named fragment route through Kida's Flask adapter.

- [Django Integration](/docs/tutorials/django-integration/) {icon=globe badge="10 minutes" description="Add a typed component to Django"}
  Configure Kida as a backend, then render a full form and a named fragment.

- [FastAPI & Starlette Integration](/docs/tutorials/starlette-integration/) {icon=zap badge="10 minutes" description="Add a typed component to FastAPI"}
  Build a form and fragment endpoint, with Starlette and streaming patterns.

- [App-Owned Local Components](/docs/tutorials/local-components/) {icon=puzzle description="Compose typed controls and product patterns with ordinary CSS"}
  Build a server-rendered search surface with scoped slots, static validation,
  accessible state, and no component-library runtime.

- [Migrate from Jinja2](/docs/tutorials/migrate-from-jinja2/) {icon=arrow-right badge=Popular description="Switch from Jinja2 to Kida"}
  Step-by-step migration with before/after examples, API mapping table, and verification steps.

- [Upgrade to 0.7](/docs/tutorials/upgrade-to-v0.7/) {icon=arrow-up badge="0.7" description="Migrate to strict-by-default and null-safe idioms"}
  Three fix patterns for the strict_undefined flip, the escape hatch, and the new `?.` / `| get` operators.

- [Refactor-Safe Templates](/docs/tutorials/refactor-safe-templates/) {icon=tree-structure badge="0.8" description="Move folders without breaking includes"}
  Use `./` / `../` for co-located partials and `@alias/` for shared libraries so folder moves become zero-edit refactors.

- [Build Custom Filters](/docs/tutorials/custom-filters/) {icon=filter description="Create your own template filters"}
  Build custom filters from scratch with examples for common use cases.

- [Agent Integration](/docs/tutorials/agent-integration/) {icon=cpu description="Wire AI agents to Kida via AMP"}
  Configure Claude, Copilot, or Cursor to produce structured reviews rendered as PR comments.

- [Terminal Rendering](/docs/tutorials/terminal-rendering/) {icon=terminal description="Build rich terminal output with colors, components, and live updates"}
  Render templates to the terminal with ANSI colors, LiveRenderer animation, and static_context optimization.
:::
