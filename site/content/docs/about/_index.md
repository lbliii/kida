---
title: "When to choose Kida for Python templates"
description: "Compare Kida with Jinja2, check whether your templates can share an environment across threads and interpret the rendering benchmarks."
draft: false
weight: 00
lang: en
type: doc
tags:
- about
keywords:
- about
- architecture
- performance
- python template engine
- jinja2 alternative
category: about
cascade:
  type: doc
icon: info
nav_title: "About"
---

# When to choose Kida for Python templates

If you're moving from Jinja2, start with a template your application already
uses. [Compare its syntax](/docs/about/comparison/), then check
[what your workers can share](/docs/about/thread-safety/) before you
[measure rendering time](/docs/about/performance/).

:::{cards}
:columns: 2
:gap: medium

:::{card} Architecture
:icon: cpu
:link: /docs/about/architecture/
:description: How Kida works internally
Lexer → Parser → Compiler → Template pipeline.
:::{/card}

:::{card} Performance
:icon: zap
:link: /docs/about/performance/
:description: Benchmarks and optimization
StringBuilder rendering, caching strategies.
:::{/card}

:::{card} Thread Safety
:icon: shield
:link: /docs/about/thread-safety/
:description: Free-threading support
PEP 703 compliance and concurrent rendering.
:::{/card}

:::{card} Syntax and Features
:icon: stack
:link: /docs/about/comparison/
:description: Kida syntax, comparisons, and when it fits
Syntax reference, Jinja2 comparison, and migration notes.
:::{/card}

:::{card} FAQ
:icon: question
:link: /docs/about/faq/
:description: Frequently asked questions
Common questions answered.
:::{/card}

:::{card} Ecosystem
:icon: layers
:link: /docs/about/ecosystem/
:description: The Python components stack
Projects around Kida's component, content, application, and transport layers.
:::{/card}

:::{/cards}
