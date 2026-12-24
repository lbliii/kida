# Kida Design Principles

Kida is a library and CLI, so "design" means the template language, the diagnostics authors read, and the Python API integrators use. Grounded in AGENTS.md, CONTRIBUTING.md, site/content/docs/, and SECURITY.md.

## Template language

- {% set %} is block-scoped; {% let %} is template-wide. {% end %} closes every block; explicit closers are accepted (AGENTS.md).
- There is no super(), {% macro %}, or {% fill %}. Use {% def %} and {% slot %} inside {% call %} (AGENTS.md).
- Top-level-only defs/regions and unknown call-parameter errors are features, not bugs (AGENTS.md).

## Diagnostics

- Errors name the problem, show the source line with a caret, and give the file, line, and column. Observed on 31c53c2: an unclosed {% for %} reports K-PAR-001 with the line where the block opened and a suggestion to add {% end %}; an undefined usrname reports the line and "Did you mean 'username'?".
- kida render --error-format json emits one kida.error/1 object (code, message, file, line, column, hint, excerpt) for agents and checkers; kida check --format json and sarif serve editors and CI.
- Error output should be plain text when not writing to a terminal and should honor NO_COLOR. TODO(lawrence): confirm whether render-time error messages must never contain ANSI codes when stderr is not a TTY. PR #483 failed because a misspelled field such as row.keys resolved to the dict method instead of raising UndefinedError.

## API design

- One Environment owns loaders, filters, caches, and policy; templates are compiled once and rendered many times, including from several threads.
- The same template renders through sync, sync stream, async, and async stream surfaces with the same output (checked by the integrator persona).
- Framework imports stay inside contrib function bodies so the core keeps zero runtime dependencies (AGENTS.md).

## Verification requirement

Run the persona checks in .cursor/skills/verify-kida/SKILL.md for changes to syntax, diagnostics, rendering, loaders, caching, async, sandboxing, escaping, or the public API.

## Open design questions

- TODO(lawrence): Confirm the preferred error column convention (0-based columns appear in CLI output; confirm this is intended).
- TODO(lawrence): Confirm whether strict undefined behavior should stay the default for all surfaces.
