---
title: Advanced
description: Advanced features for framework authors and power users
draft: false
weight: 60
lang: en
type: doc
tags:
- advanced
keywords:
- advanced
- framework
- internals
category: advanced
cascade:
  type: doc
icon: cpu
---

# Advanced

Features for framework authors, SSG/SSR builders, and power users who need to go beyond standard template rendering.

:::{cards}
:columns: 2
:gap: medium

- [Static Analysis](/docs/advanced/analysis/) {icon=magnifying-glass description="Analyze templates for dependencies, purity, and caching potential"}
  Extract dependency paths, validate contexts, and plan caching strategies.

- [T-Strings (PEP 750)](/docs/advanced/t-strings/) {icon=shield description="Auto-escaping HTML and composable regex via Python 3.14 t-strings"}
  Use the `k()` and `r()` tag functions for safe interpolation.

- [Compiler Internals](/docs/advanced/compiler/) {icon=cpu description="F-string coalescing, AST preservation, and render modes"}
  Understand and tune the compilation pipeline.

- [Worker Auto-Tuning](/docs/advanced/workers/) {icon=zap description="Workload-aware parallelization for free-threaded Python"}
  Optimal worker counts, template scheduling, and environment detection.

- [Security Hardening](/docs/advanced/security/) {icon=shield description="Context-specific escaping, URL validation, and attribute safety"}
  Protect against XSS in JavaScript, CSS, and URL contexts.

- [Profiling](/docs/advanced/profiling/) {icon=cpu description="Opt-in render instrumentation with zero overhead when disabled"}
  Track block timings, macro calls, includes, and filter usage.

- [Block Caching](/docs/advanced/block-caching/) {icon=database description="Connect analysis results to runtime block caching"}
  Cache site-scoped blocks for 40-60% faster builds.

- [Render Capture and Manifests](/docs/advanced/render-capture/) {icon=database description="Record rendered block facts for build tooling"}
  Compare builds, inspect freeze-cache candidates, and derive search indexes.

- [Scoped Slots](/docs/advanced/scoped-slots/) {icon=layers description="Pass data back from components to callers"}
  Use `let:` bindings on slots for data-driven component APIs.

- [Content Stacks](/docs/advanced/content-stacks/) {icon=stack description="Collect content from nested templates"}
  Use `{% push %}` and `{% stack %}` for deferred CSS, JS, and meta tags.

- [Sandbox](/docs/advanced/sandbox/) {icon=lock description="Restricted execution for untrusted templates"}
  Limit attribute access, function calls, and imports.

- [CSP Nonces](/docs/advanced/csp/) {icon=shield description="Content Security Policy nonce injection"}
  Auto-inject nonces into `<script>` and `<style>` tags.

- [Coverage](/docs/advanced/coverage/) {icon=check-circle description="Measure template render coverage"}
  Track which blocks, branches, and filters execute.

- [Type Checking](/docs/advanced/type-checking/) {icon=code description="Static type analysis for template contexts"}
  Catch missing variables and type mismatches before rendering.

- [Accessibility Linting](/docs/advanced/a11y-linting/) {icon=eye description="Check templates for accessibility issues"}
  Detect missing alt text, form labels, and ARIA attributes.

- [Formatter](/docs/advanced/formatter/) {icon=list description="Auto-format template source code"}
  Normalize indentation, whitespace, and tag style.
:::
