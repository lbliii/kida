# Security reviewer

A reviewer who checks that Kida escapes untrusted data, limits untrusted templates as documented, and keeps loaders inside their roots.

## Sub-features

- Autoescape default and the safe filter.
- SandboxedEnvironment, SandboxPolicy, SecurityError, max_range, max_output_size.
- FileSystemLoader path traversal rejection.
- Escape audit and markup security analysis.

## How to get to it (user POV)

The reviewer reads SECURITY.md, renders hostile data through default environments, tries sandbox pivots, and tries template names that escape the loader root.

## Driving it with persona_checks.py

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py security
~~~

Runs a security driver against the public API, then the security pytest suites.

## Gotchas

- Kida escapes / as \/ in HTML text.
- SandboxedEnvironment is defense-in-depth, not an isolation boundary (SECURITY.md).
- SECURITY.md says a sandbox property failure is a security finding, not a flake.
