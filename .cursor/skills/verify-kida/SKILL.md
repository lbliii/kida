---
name: verify-kida
description: End-to-end verification of Kida (kida-templates template and server-side component engine) across four personas - template author, framework integrator, security reviewer, and downstream consumer (Chirp and Furatena). Use before merging changes to syntax, diagnostics, rendering, loaders, caching, async, free-threading, sandboxing, escaping, the CLI, or the public API.
---

# Verify Kida

Project-local verification skill for Kida, organized by persona. Each persona has two layers:

1. **Deterministic pass/fail checks:** real CLI runs (kida render, kida check, kida fmt), real Python API calls against this checkout's src/kida, the repo's own pytest suites, and downstream test suites run against this checkout. All driven by one helper script.
2. **Advisory critique rubric:** what that persona would find confusing, slow, unsafe, or broken. Reported as commentary, never a silent merge blocker.

Kida is a library with a CLI, so its users are developers. The personas come from the code: the template syntax and diagnostics (parser/, template/error_enhancement.py, _cli/), the Environment/loader/cache/async APIs that frameworks embed (environment/, bytecode_cache.py, contrib/), the escaping and sandbox code (utils/html.py, sandbox.py), and the downstream packages that depend on kida-templates (Chirp, Furatena, Milo CLI).

## Persona skills (nested)

- **Template author (syntax, inheritance, filters, CLI, error messages with line/column):** [author/SKILL.md](author/SKILL.md) - proven end to end.
- **Framework integrator (Python API, loaders, caching, async and streaming, free-threading):** [integrator/SKILL.md](integrator/SKILL.md) - proven end to end.
- **Security reviewer (autoescape, sandbox, path traversal, injection):** [security/SKILL.md](security/SKILL.md) - proven end to end.
- **Downstream consumer (public API contract, Chirp and Furatena suites against this kida):** [downstream/SKILL.md](downstream/SKILL.md) - proven end to end.

Feature map index: [features/README.md](features/README.md).

## Merge bar

- **BLOCKER (holds merge):** any deterministic check fails; unescaped output from a default environment; a sandbox pivot that stops raising SecurityError; loader path traversal that stops being rejected; diagnostics that lose the error code, file, line, or suggestion; render surfaces (sync, stream, async) that disagree; thread-safety failures; public API or downstream (Chirp, Furatena) failures caused by the change.
- **FOLLOW-UP (do not hold merge):** advisory critique findings, and failures already present on origin/main (record them; don't fix them silently in an unrelated PR). Downstream failures must be compared with the same downstream suite run against origin/main's kida before they are blamed on the branch.

## Launch

- **Environment:** Python 3.14t (.python-version is 3.14.2t). In a fresh worktree run make setup && make install. The helper sets PYTHON_GIL=0 and NO_COLOR=1 for every subprocess.
- **No server:** Kida is a library and CLI, so verification starts no server and uses no port. Never touch port 8140 or processes you did not start.
- **Fixtures:** templates are written into temporary directories created by the helper; tracked files and examples are never edited.

## Doctor

~~~sh
PYTHON_GIL=0 .venv/bin/kida --version      # expect kida 0.16.x, free-threaded
PYTHON_GIL=0 .venv/bin/python -c "import sys, kida; print(kida.__file__, sys._is_gil_enabled())"   # this checkout's src/kida, False
git rev-parse --short HEAD
~~~

## Drive

~~~sh
make verify-personas                         # author, integrator, security, downstream (kida contract suites only)
make verify-personas CHIRP=/Users/lbeezr/Developer/chirp FURATENA=/Users/lbeezr/Developer/furatena   # plus downstream suites
# or one persona:
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py author
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py integrator
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py security
PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py downstream --chirp <chirp checkout> --furatena <furatena checkout>
~~~

Exit code 0 means every deterministic check passed. Then apply the persona's critique rubric to the evidence.

## Evidence

- .verify-artifacts/<persona>/<run-id>/ (gitignored): report.md, report.json, CLI transcripts (cli-*.txt, cli-*.json), driver output (*-api.txt), and pytest logs.
- Proof standards: drive the real user path (the kida CLI and the public Python API), capture the command or call and its output, check side effects (exit codes, escaped output, exception types), and keep evidence after cleanup.

## Cleanup

- The helper removes its temporary directories and downstream worktrees (git worktree remove --force on the temporary path only). Evidence stays.
- Never kill by process name. Never modify the Chirp or Furatena checkouts; downstream runs use detached temporary worktrees.

## Helpers

- scripts/verify/persona_checks.py - executable; --help lists personas and options. --run-id names the evidence directory; --out overrides it.

## Gotchas

- Kida escapes / as \/ in HTML output, so <script> renders as &lt;script&gt;alert(1)&lt;\/script&gt;.
- Undefined variables raise UndefinedError by default; examples such as examples/file_loader need their context supplied (nav_items).
- A relative template name such as ../x.html is rejected with "requires a caller template"; absolute and escaping paths raise TemplateNotFoundError.
- Chirp's origin is the fork lbeezr/chirp; the helper prefers upstream/main and falls back to origin/main.
- The random-seed fuzz job in CI (KIDA_FUZZ=random) is not part of these checks; see docs/maintenance/BASELINE.md.

## Maintenance loop

Run /maintain-verification-skill periodically to keep the feature map aligned with new syntax, diagnostics, loaders, render surfaces, sandbox policy, and downstream consumers.
