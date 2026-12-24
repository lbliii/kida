# Framework integrator

A framework or tool author who embeds Kida: configures Environment and loaders, caches templates, and renders from async code and threads.

## Sub-features

- Environment, FileSystemLoader, DictLoader, ChoiceLoader, PrefixLoader, PackageLoader.
- Template cache, fragment cache, bytecode cache, precompile.
- render, render_stream, render_async, render_stream_async, render_block.
- Free-threading safety and contrib adapters (Flask, Starlette, Django).

## How to get to it (user POV)

The integrator installs kida-templates, creates an Environment with a loader, compiles templates once, and renders per request, possibly concurrently.

## Driving it with persona_checks.py

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py integrator
~~~

Runs an API driver (surface parity, cache hits, 8-thread rendering), then the integrator and thread-safety pytest suites.

## Gotchas

- Thread-safety suites need PYTHON_GIL=0; the helper sets it.
- One randomized thread stress test may skip depending on configuration.
