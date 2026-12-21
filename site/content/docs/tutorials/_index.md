---
title: "Kida tutorials for Python web apps and reports"
description: "Add Kida to Flask, Django or FastAPI, migrate a Jinja project or generate a report."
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
nav_title: "Tutorials"
---

# Kida tutorials for Python web apps and reports

[Start with a Python script](/docs/get-started/) or pick the framework
you already use. Each framework tutorial builds a form on Python 3.14+
and returns just the part of the page that changes.

- [Flask](/docs/tutorials/flask-integration/) uses the Kida adapter.
- [Django](/docs/tutorials/django-integration/) adds a template backend.
- [FastAPI and Starlette](/docs/tutorials/starlette-integration/) includes streaming examples.

## Reuse templates

- [Build a search form with local components](/docs/tutorials/local-components/) and check its calls.
- [Move a directory without breaking includes](/docs/tutorials/refactor-safe-templates/) using relative paths and aliases.
- [Write a custom filter](/docs/tutorials/custom-filters/) to format your data.

## Migrate or upgrade

[Compare Jinja macros and Kida components](/docs/tutorials/component-comparison/)
before [porting a template](/docs/tutorials/migrate-from-jinja2/).
For older Kida projects, see the changes to
[undefined variables in 0.7](/docs/tutorials/upgrade-to-v0.7/) and
[optional chaining in 0.8](/docs/tutorials/upgrade-to-v0.8/).

## Render outside the browser

[Build a terminal display](/docs/tutorials/terminal-rendering/) or
[turn an agent review into a pull request comment](/docs/tutorials/agent-integration/).
