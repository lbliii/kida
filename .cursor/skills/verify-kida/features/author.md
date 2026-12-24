# Template author

A developer who writes Kida templates and reads Kida's diagnostics when something is wrong.

## Sub-features

- Syntax: {{ }}, {% %}, {# #}, {% end %} closers, {% def %}/{% slot %}/{% call %}, {% let %}/{% set %}.
- Inheritance ({% extends %}, {% block %}), {% include %}, render_block.
- Filters and defaults.
- CLI: kida render, kida check, kida fmt, JSON and SARIF diagnostics.
- Error messages with code, file, line, column, and suggestions.

## How to get to it (user POV)

The author runs kida render template.html --set k=v or kida check templates/, or calls Environment(...).get_template(...).render(...) from Python, and reads stderr when it fails.

## Driving it with persona_checks.py

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py author
~~~

Writes fixture templates in a temp directory, runs the CLI, runs an API driver, then runs the author-facing pytest suites.

## Gotchas

- Error columns in CLI output appear 0-based (bad.html:4:0).
- Undefined variables raise UndefinedError by default, so examples need their full context.
