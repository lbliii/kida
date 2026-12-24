---
name: verify-kida-integrator
description: Verify Kida from the framework integrator persona - the Python API, loaders, template caching, sync/stream/async render surfaces, and free-threaded thread safety.
---

# Verify Kida - Framework Integrator Persona

A framework integrator embeds Kida in a web framework or site generator (Chirp, Furatena, Flask/Starlette/Django adapters in kida.contrib), configures loaders and caches, and renders from async handlers and many threads.

## Deterministic check (pass/fail gate)

~~~sh
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py integrator --run-id <run-id>
~~~

Checks: the interpreter runs free-threaded; sync render, sync stream, render_async, and render_stream_async produce identical HTML for an inherited template; the template cache records hits; 8 threads x 200 renders on one Environment finish without errors; integrator pytest suites pass (public API snapshot and classification, release contract, async rendering and features, render surface parity, bytecode cache, contrib adapters); thread-safety and concurrency suites pass with the GIL off.

Evidence: .verify-artifacts/integrator/<run-id>/.

## Advisory critique rubric (report only, not a gate)

- **API stability:** does the change touch names in tests/test_public_api_snapshot.py or submodule APIs frameworks import?
- **Async parity:** do async and streaming surfaces keep the same semantics, escaping, and limits as sync rendering?
- **Caching:** are cache keys correct across loaders, auto-reload, and bytecode caches?
- **Free-threading:** is new shared state immutable, lock-guarded, or copy-on-write (src/kida steward guardrails)?

See [../features/integrator.md](../features/integrator.md).
