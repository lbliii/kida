---
name: verify-kida-author
description: Verify Kida from the template author persona - CLI render/check/fmt, inheritance, includes, blocks, filters, autoescape, and error messages with file, line, column, and suggestions.
---

# Verify Kida - Template Author Persona

A template author writes Kida templates, renders them with the kida CLI or a small Python script, and relies on error messages to find mistakes.

## Deterministic check (pass/fail gate)

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py author --run-id <run-id>
~~~

Checks: kida imports with the GIL off; kida --version; kida render renders --set values and escapes HTML; an unclosed block makes kida render exit non-zero with K-PAR-001, the file:line, and a Suggestion; --error-format json emits kida.error/1 with integer line and column and a hint; kida check fails and names the broken file in text and JSON; kida fmt exists; inheritance, include, render_block, filters (default, length, join), and DictLoader behave; UndefinedError names the variable, line, and "Did you mean"; an unknown filter suggests the closest name with line:column; an unclosed block names where it opened; a missing template names the template and search path; author-facing pytest suites pass (error message snapshots, filters, modern syntax, relative resolution, CLI).

Evidence: .verify-artifacts/author/<run-id>/.

## Advisory critique rubric (report only, not a gate)

- **Error clarity:** does each error say what is wrong, where (file, line, column), and how to fix it, without internal traceback frames?
- **Syntax traps:** are Jinja habits that differ in Kida ({% set %} scope, no super()/macro, {% end %}) explained in the message or linked docs?
- **CLI ergonomics:** are kida render data options (--data, --data-str, --set) and exit codes predictable for scripts?
- **Formatting:** does kida fmt preserve meaning and leave valid templates valid?

See [../features/author.md](../features/author.md).
