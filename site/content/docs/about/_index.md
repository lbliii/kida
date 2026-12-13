---
title: About
description: Architecture, performance, comparisons, and design philosophy for the Kida Python template engine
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
---

# About

Understand Kida's design, performance profile, and where it fits as a Python template
engine or Jinja2 alternative.

:::{cards}
:columns: 2
:gap: medium

- [Architecture](/docs/about/architecture/) {icon=cpu description="How Kida works internally"}
  Lexer → Parser → Compiler → Template pipeline.

- [Performance](/docs/about/performance/) {icon=zap description="Benchmarks and optimization"}
  StringBuilder rendering, caching strategies.

- [Thread Safety](/docs/about/thread-safety/) {icon=shield description="Free-threading support"}
  PEP 703 compliance and concurrent rendering.

- [Syntax and Features](/docs/about/comparison/) {icon=stack description="Kida syntax, comparisons, and when it fits"}
  Syntax reference, Jinja2 comparison, and migration notes.

- [FAQ](/docs/about/faq/) {icon=question description="Frequently asked questions"}
  Common questions answered.

- [Ecosystem](/docs/about/ecosystem/) {icon=layers description="The Python components stack"}
  Projects around Kida's component, content, application, and transport layers.
:::
