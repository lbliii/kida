---
name: verify-kida-security
description: Verify Kida from the security reviewer persona - autoescape defaults, the safe opt-out, SandboxedEnvironment pivots and limits, and FileSystemLoader path traversal.
---

# Verify Kida - Security Reviewer Persona

A security reviewer checks that untrusted data cannot inject markup, that untrusted template source is contained as documented, and that template names cannot read files outside the loader root.

## Deterministic check (pass/fail gate)

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py security --run-id <run-id>
~~~

Checks: autoescape defaults to on and escapes <script> in text and attribute contexts; the sandbox blocks __class__, __mro__, __init__.__globals__, and __subclasses__ pivots with SecurityError; the sandbox caps range() loops (max_range, default 10,000); FileSystemLoader rejects /etc/passwd, ../outside.html, and a/../../outside.html; security pytest suites pass (sandbox, sandbox fuzz properties, callable policy, policy branches, markup security, escape audit, security policy versions). The observed | safe output is recorded in the report notes.

Evidence: .verify-artifacts/security/<run-id>/.

## Advisory critique rubric (report only, not a gate)

- **Escaping contexts:** are new output contexts (attributes, URLs, <script>, CSS, terminal, Markdown) escaped correctly?
- **Sandbox scope:** does the change widen what templates can reach? SandboxedEnvironment is defense-in-depth, not isolation (SECURITY.md).
- **safe usage:** are new uses of safe or Markup justified?
- **Disclosure:** suspected escapes follow the private reporting protocol in SECURITY.md.

See [../features/security.md](../features/security.md).
