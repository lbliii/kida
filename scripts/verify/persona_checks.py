#!/usr/bin/env python3
"""Deterministic persona checks for the verify-kida skill.

Usage (from the kida repo root, after make setup && make install):

    PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py author
    PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py integrator
    PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py security
    PYTHON_GIL=0 .venv/bin/python scripts/verify/persona_checks.py downstream \
        --chirp /Users/lbeezr/Developer/chirp --furatena /Users/lbeezr/Developer/furatena

Each run writes evidence to .verify-artifacts/<persona>/<run-id>/ (report.json,
report.md, plus CLI transcripts and pytest logs) and exits non-zero if any check
fails. Kida is a library, so no server is started and no port is used.
Downstream checks use detached temporary git worktrees and never modify the
downstream checkouts.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PYTHON = REPO / ".venv" / "bin" / "python"
KIDA = REPO / ".venv" / "bin" / "kida"
UV = shutil.which("uv") or "/opt/homebrew/bin/uv"


class Report:
    def __init__(self, persona: str, out: Path) -> None:
        self.persona = persona
        self.out = out
        self.checks: list[dict] = []
        self.notes: list[str] = []
        out.mkdir(parents=True, exist_ok=True)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")
        return bool(ok)

    def save(self, name: str, text: str) -> None:
        (self.out / name).write_text(text)

    def finish(self, sha: str) -> int:
        failed = [c for c in self.checks if not c["ok"]]
        data = {
            "persona": self.persona,
            "commit": sha,
            "generated_at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            "passed": len(self.checks) - len(failed),
            "failed": len(failed),
            "checks": self.checks,
            "notes": self.notes,
        }
        (self.out / "report.json").write_text(json.dumps(data, indent=2) + "\n")
        lines = [
            f"# verify-kida: {self.persona}",
            "",
            f"- commit: {sha}",
            f"- result: {'PASS' if not failed else 'FAIL'} ({data['passed']} passed, {data['failed']} failed)",
            "",
            "| Check | Result | Detail |",
            "|---|---|---|",
        ]
        for c in self.checks:
            detail = c["detail"].replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {c['name']} | {'PASS' if c['ok'] else 'FAIL'} | {detail} |")
        if self.notes:
            lines += ["", "## Notes", ""] + [f"- {n}" for n in self.notes]
        (self.out / "report.md").write_text("\n".join(lines) + "\n")
        print(f"evidence: {self.out}")
        return 1 if failed else 0


def git_sha() -> str:
    return subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], cwd=REPO, capture_output=True, text=True
    ).stdout.strip()


def env_base() -> dict[str, str]:
    env = dict(os.environ, PYTHON_GIL="0", NO_COLOR="1")
    env.pop("FORCE_COLOR", None)
    return env


def run(cmd: list[str], cwd: Path, timeout: int = 900) -> tuple[int, str, str]:
    p = subprocess.run(
        cmd, cwd=cwd, env=env_base(), capture_output=True, text=True, timeout=timeout
    )
    return p.returncode, p.stdout, p.stderr


def snippet(text: str, n: int = 220) -> str:
    return " ".join(text.split())[:n]


def pytest_summary(stdout: str, rc: int) -> str:
    for line in reversed(stdout.splitlines()):
        if re.search(r"\d+ (passed|failed|error)", line):
            return line.strip("= ")
    # Some suites (for example Chirp's) omit the summary line; count progress characters.
    dots = "".join(
        line.split()[0] for line in stdout.splitlines() if re.match(r"^[.FEsxX]+\s+\[", line)
    )
    if dots:
        return (
            f"{dots.count('.')} passed, {dots.count('F') + dots.count('E')} failed, "
            f"{dots.count('s')} skipped (counted from progress output)"
        )
    return f"exit {rc}"


def pytest_run(
    paths: list[str], log: Path, cwd: Path = REPO, extra: list[str] | None = None
) -> tuple[int, str]:
    rc, out, err = run(
        [str(PYTHON), "-m", "pytest", "-q", "-p", "no:cacheprovider", *(extra or []), *paths],
        cwd=cwd,
    )
    log.write_text(out + err)
    return rc, pytest_summary(out, rc)


def driver(rep: Report, code: str, name: str) -> dict:
    """Run a Python driver against this checkout's src/ and return its JSON result."""
    p = subprocess.run(
        [str(PYTHON), "-c", code],
        cwd=rep.out,
        env=dict(env_base(), PYTHONPATH=str(REPO / "src")),
        capture_output=True,
        text=True,
        timeout=600,
    )
    rep.save(name + ".txt", p.stdout + "\n--- stderr ---\n" + p.stderr)
    try:
        return json.loads(p.stdout.strip().splitlines()[-1])
    except Exception:
        return {"_error": snippet(p.stderr or p.stdout, 400)}


# ------------------------------------------------------------ template author
AUTHOR_DRIVER = r"""
import json, tempfile
from pathlib import Path
from kida import Environment, FileSystemLoader, DictLoader
import kida

root = Path(tempfile.mkdtemp(prefix="verify-kida-author-"))
(root / "base.html").write_text("<html><title>{% block title %}base{% end %}</title><body>{% block body %}{% end %}</body></html>")
(root / "page.html").write_text('{% extends "base.html" %}{% block title %}{{ title }}{% end %}{% block body %}<p>{{ body }}</p><ul>{% for i in items %}<li>{{ i | upper }}</li>{% end %}</ul>{% end %}')
(root / "frag.html").write_text('<section>{% block list %}<ul>{% for i in items %}<li>{{ i }}</li>{% end %}</ul>{% end %}</section>')
(root / "inc.html").write_text('A{% include "frag.html" %}B')
(root / "filters.html").write_text('{{ price | default(0) }}|{{ items | length }}|{{ ["a","b"] | join("-") }}|{{ missing | default("d") }}')
env = Environment(loader=FileSystemLoader(str(root)))
r = {"kida_file": kida.__file__, "version": kida.__version__}
def cap(fn):
    try:
        return fn()
    except Exception as e:
        return f"EXC {type(e).__name__}: {e}"
r["inherit"] = cap(lambda: env.get_template("page.html").render(title="T", body="<b>x</b>", items=["a", "b"]))
r["include"] = cap(lambda: env.get_template("inc.html").render(items=["q"]))
r["block"] = cap(lambda: env.get_template("frag.html").render_block("list", items=["z"]))
r["filters"] = cap(lambda: env.get_template("filters.html").render(items=[1, 2, 3]))
r["dict_loader"] = cap(lambda: Environment(loader=DictLoader({"a.kida": "hi {{ n }}"})).get_template("a.kida").render(n="x"))
errors = {}
cases = {
    "undefined": ("<p>ok</p>\n{{ usrname }}\n", {"username": "a"}),
    "unknown_filter": ("{{ x | uper }}", {"x": "a"}),
    "unclosed": ("<ul>\n{% for i in items %}\n<li>{{ i }}\n", {"items": []}),
    "missing_template": None,
}
for key, case in cases.items():
    try:
        if case is None:
            env.get_template("nope.html")
        else:
            Environment().from_string(case[0]).render(**case[1])
        errors[key] = {"type": None, "text": "no error"}
    except Exception as e:
        errors[key] = {"type": type(e).__name__, "text": str(e)}
r["errors"] = errors
print(json.dumps(r))
"""


def persona_author(rep: Report) -> None:
    rc, out, err = run(
        [str(PYTHON), "-c", "import sys, kida; print(kida.__version__, sys._is_gil_enabled())"],
        REPO,
    )
    rep.check(
        "kida imports on free-threaded Python (GIL off)",
        rc == 0 and out.split()[-1:] == ["False"],
        out.strip() or snippet(err),
    )
    rc, out, err = run([str(KIDA), "--version"], REPO)
    rep.check("kida --version runs", rc == 0, out.strip() or snippet(err))

    tmp = Path(tempfile.mkdtemp(prefix="verify-kida-cli-"))
    try:
        (tmp / "ok.html").write_text(
            "Hello {{ name }}\n{% if show %}shown{% end %}\n<p>{{ raw }}</p>\n"
        )
        (tmp / "bad.html").write_text("<h1>{{ title }}</h1>\n{% for x in items %}\n<li>{{ x }}\n")
        rc, out, err = run(
            [
                str(KIDA),
                "render",
                "ok.html",
                "--set",
                "name=World",
                "--set",
                "show=true",
                "--set",
                "raw=<b>x</b>",
            ],
            tmp,
        )
        rep.save("cli-render-ok.txt", out + err)
        rep.check(
            "kida render renders values and escapes HTML",
            rc == 0 and "Hello World" in out and "shown" in out and "&lt;b&gt;x&lt;/b&gt;" in out,
            snippet(out),
        )
        rc, out, err = run([str(KIDA), "render", "bad.html"], tmp)
        rep.save("cli-render-error.txt", out + err)
        rep.check(
            "kida render reports an unclosed block with file, line, code, and suggestion",
            rc != 0 and "K-PAR-001" in err and "bad.html:" in err and "Suggestion:" in err,
            f"exit {rc}; {snippet(err)}",
        )
        rc, out, err = run([str(KIDA), "render", "bad.html", "--error-format", "json"], tmp)
        rep.save("cli-render-error.json", err)
        try:
            j = json.loads(err)
        except Exception:
            j = {}
        rep.check(
            "kida render --error-format json gives kida.error/1 with line and column",
            rc != 0
            and j.get("schema") == "kida.error/1"
            and isinstance(j.get("line"), int)
            and isinstance(j.get("column"), int)
            and bool(j.get("hint")),
            f"line={j.get('line')} column={j.get('column')} code={j.get('code')}",
        )
        rc, out, err = run([str(KIDA), "check", "."], tmp)
        rep.save("cli-check.txt", out + err)
        rep.check(
            "kida check fails on the broken template and names it",
            rc != 0 and "bad.html" in out + err,
            f"exit {rc}; {snippet(out + err)}",
        )
        rc, out, err = run([str(KIDA), "check", ".", "--format", "json"], tmp)
        rep.save("cli-check.json", out)
        try:
            j = json.loads(out)
            codes = [d.get("code") for d in j.get("diagnostics", [])]
        except Exception:
            codes = []
        rep.check(
            "kida check --format json reports K-PAR-001",
            rc != 0 and "K-PAR-001" in codes,
            f"codes={codes}",
        )
        rc, out, err = run([str(KIDA), "fmt", "--help"], tmp)
        rep.check("kida fmt is available", rc == 0, snippet(out))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    r = driver(rep, AUTHOR_DRIVER, "author-api")
    e = r.get("errors", {})
    inh = r.get("inherit", str(r))
    rep.check(
        "inheritance renders child blocks into the base and escapes data",
        inh.startswith("<html><title>T</title>")
        and "&lt;b&gt;x&lt;/b&gt;" in inh
        and "<li>A</li>" in inh,
        snippet(inh),
    )
    inc = r.get("include", "")
    rep.check(
        "include renders the fragment inside its host",
        inc.startswith("A<section>") and "<li>q</li>" in inc,
        snippet(inc),
    )
    blk = r.get("block", "")
    rep.check(
        "render_block returns only the named block",
        blk.strip().startswith("<ul>") and "<section>" not in blk,
        snippet(blk),
    )
    rep.check(
        "filters default, length, join behave",
        r.get("filters") == "0|3|a-b|d",
        repr(r.get("filters")),
    )
    rep.check("DictLoader renders", r.get("dict_loader") == "hi x", repr(r.get("dict_loader")))
    u = e.get("undefined", {})
    rep.check(
        "undefined variable error names the variable, line, and a 'did you mean' hint",
        u.get("type") == "UndefinedError"
        and "usrname" in u.get("text", "")
        and ":2" in u.get("text", "")
        and "username" in u.get("text", ""),
        f"{u.get('type')}: {snippet(u.get('text', ''))}",
    )
    f = e.get("unknown_filter", {})
    rep.check(
        "unknown filter error suggests the closest filter with line:column",
        "uper" in f.get("text", "")
        and "upper" in f.get("text", "")
        and re.search(r":1:\d+", f.get("text", "")) is not None,
        f"{f.get('type')}: {snippet(f.get('text', ''))}",
    )
    c = e.get("unclosed", {})
    rep.check(
        "unclosed block error names the block and where it opened",
        "for" in c.get("text", "") and "line 2" in c.get("text", ""),
        f"{c.get('type')}: {snippet(c.get('text', ''))}",
    )
    m = e.get("missing_template", {})
    rep.check(
        "missing template error names the template and search path",
        m.get("type") == "TemplateNotFoundError" and "nope.html" in m.get("text", ""),
        f"{m.get('type')}: {snippet(m.get('text', ''))}",
    )

    rc, summary = pytest_run(
        [
            "tests/snapshots/test_error_messages.py",
            "tests/test_kida_filters.py",
            "tests/test_kida_modern_syntax.py",
            "tests/test_relative_template_resolution.py",
            "tests/test_cli.py",
            "tests/terminal/test_cli_render.py",
        ],
        rep.out / "author-pytest.txt",
    )
    rep.check(
        "author-facing suites pass (errors, filters, syntax, resolution, CLI)", rc == 0, summary
    )


# ------------------------------------------------------- framework integrator
INTEGRATOR_DRIVER = r"""
import asyncio, json, sys, tempfile, threading
from pathlib import Path
from kida import Environment, FileSystemLoader
import kida

root = Path(tempfile.mkdtemp(prefix="verify-kida-int-"))
(root / "base.html").write_text("<html>{% block body %}base{% end %}</html>")
(root / "page.html").write_text('{% extends "base.html" %}{% block body %}<p>{{ name }}</p>{% end %}')
env = Environment(loader=FileSystemLoader(str(root)))
t = env.get_template("page.html")
r = {"gil_enabled": sys._is_gil_enabled(), "free_threading_flag": bool(kida.is_free_threading_enabled())}
r["sync"] = t.render(name="s")
r["stream"] = "".join(t.render_stream(name="s"))
async def go():
    a = await t.render_async(name="s")
    chunks = [c async for c in t.render_stream_async(name="s")]
    return a, chunks
a, chunks = asyncio.run(go())
r["async"] = a
r["async_stream"] = "".join(chunks)
r["async_stream_chunks"] = len(chunks)
env.get_template("page.html")
r["cache"] = env.cache_info().get("template")

errors = []
outputs = set()
def work(i):
    try:
        for j in range(200):
            outputs.add(env.get_template("page.html").render(name=f"t{i}"))
    except Exception as e:
        errors.append(repr(e))
threads = [threading.Thread(target=work, args=(i,)) for i in range(8)]
for x in threads:
    x.start()
for x in threads:
    x.join()
r["thread_errors"] = errors
r["thread_outputs"] = len(outputs)
print(json.dumps(r))
"""


def persona_integrator(rep: Report) -> None:
    r = driver(rep, INTEGRATOR_DRIVER, "integrator-api")
    rep.check(
        "running free-threaded (GIL disabled)",
        r.get("gil_enabled") is False,
        f"gil_enabled={r.get('gil_enabled')} {r.get('_error', '')}",
    )
    sync = r.get("sync")
    rep.check(
        "sync, sync stream, async, and async stream render the same HTML",
        bool(sync)
        and r.get("stream") == sync
        and r.get("async") == sync
        and r.get("async_stream") == sync,
        f"sync={sync!r} async_stream_chunks={r.get('async_stream_chunks')}",
    )
    cache = r.get("cache") or {}
    rep.check("template cache records hits", (cache.get("hits") or 0) > 0, json.dumps(cache))
    rep.check(
        "8 threads x 200 renders share one environment without errors",
        r.get("thread_errors") == [] and r.get("thread_outputs") == 8,
        f"errors={r.get('thread_errors')} distinct_outputs={r.get('thread_outputs')}",
    )
    rc, summary = pytest_run(
        [
            "tests/test_public_api_snapshot.py",
            "tests/test_public_api_classification.py",
            "tests/test_release_contract.py",
            "tests/test_kida_async_rendering.py",
            "tests/test_kida_async_features.py",
            "tests/test_render_surface_parity.py",
            "tests/test_kida_bytecode_cache.py",
            "tests/contrib",
        ],
        rep.out / "integrator-pytest.txt",
    )
    rep.check(
        "integrator suites pass (public API, release contract, async, parity, bytecode cache, contrib)",
        rc == 0,
        summary,
    )
    rc, summary = pytest_run(
        [
            "tests/test_kida_stress_test.py",
            "tests/test_lru_cache_concurrency.py",
            "tests/test_bytecode_cache_concurrency.py",
            "tests/test_randomized_thread_stress.py",
        ],
        rep.out / "integrator-thread-safety.txt",
        extra=["--timeout=300"],
    )
    rep.check("thread-safety and concurrency suites pass with GIL off", rc == 0, summary)


# ---------------------------------------------------------- security reviewer
SECURITY_DRIVER = r"""
import json, tempfile
from pathlib import Path
from kida import Environment, FileSystemLoader, SandboxedEnvironment

r = {}
env = Environment()
r["autoescape_default"] = env.autoescape
r["escaped"] = env.from_string("{{ x }}").render(x="<script>alert(1)<\/script>")
r["safe"] = env.from_string("{{ x | safe }}").render(x="<i>a</i>")
r["attr_escaped"] = env.from_string('<a title="{{ x }}">y</a>').render(x='"><script>')
sbx = SandboxedEnvironment()
for key, src in {
    "class": "{{ ''.__class__ }}",
    "mro": "{{ ().__class__.__mro__ }}",
    "globals": "{{ x.__init__.__globals__ }}",
    "subclasses": "{{ ''.__class__.__base__.__subclasses__() }}",
}.items():
    try:
        sbx.from_string(src).render(x=print)
        r["sbx_" + key] = "NOT BLOCKED"
    except Exception as e:
        r["sbx_" + key] = f"{type(e).__name__}: {str(e).splitlines()[0]}"
try:
    sbx.from_string("{% for i in range(100000) %}x{% end %}").render()
    r["sbx_range"] = "NOT BLOCKED"
except Exception as e:
    r["sbx_range"] = f"{type(e).__name__}: {str(e).splitlines()[0]}"
root = Path(tempfile.mkdtemp(prefix="verify-kida-sec-"))
(root / "ok.html").write_text("ok")
fs = Environment(loader=FileSystemLoader(str(root)))
for name in ["/etc/passwd", "../outside.html", "a/../../outside.html"]:
    try:
        fs.get_template(name)
        r["path_" + name] = "NOT BLOCKED"
    except Exception as e:
        r["path_" + name] = f"{type(e).__name__}"
print(json.dumps(r))
"""


def persona_security(rep: Report) -> None:
    r = driver(rep, SECURITY_DRIVER, "security-api")
    rep.check(
        "autoescape is on by default and escapes script tags",
        r.get("autoescape_default") is True
        and r.get("escaped") == "&lt;script&gt;alert(1)&lt;" + chr(92) + "/script&gt;",
        f"autoescape={r.get('autoescape_default')} out={r.get('escaped')!r} {r.get('_error', '')}",
    )
    rep.check(
        "attribute values are escaped",
        "<script>" not in r.get("attr_escaped", "<script>"),
        repr(r.get("attr_escaped")),
    )
    rep.notes.append(
        f"'| safe' output observed: {r.get('safe')!r} (documented opt-out of escaping)."
    )
    for key in ["class", "mro", "globals", "subclasses"]:
        v = r.get("sbx_" + key, "")
        rep.check(f"sandbox blocks {key} pivot", v.startswith("SecurityError"), v)
    rng = str(r.get("sbx_range", ""))
    rep.check(
        "sandbox caps range() loops",
        rng.split(":")[0] in {"SecurityError", "TemplateRuntimeError"},
        rng,
    )
    for name in ["/etc/passwd", "../outside.html", "a/../../outside.html"]:
        v = r.get("path_" + name, "")
        rep.check(f"FileSystemLoader rejects {name}", v == "TemplateNotFoundError", v)
    rc, summary = pytest_run(
        [
            "tests/unit/test_sandbox.py",
            "tests/test_sandbox_fuzz.py",
            "tests/test_sandbox_callable_policy.py",
            "tests/test_sandbox_policy_branches.py",
            "tests/test_markup_security.py",
            "tests/analysis/test_escape_audit.py",
            "tests/test_security_policy_versions.py",
        ],
        rep.out / "security-pytest.txt",
    )
    rep.check(
        "security suites pass (sandbox, sandbox fuzz, markup, escape audit, policy versions)",
        rc == 0,
        summary,
    )


# --------------------------------------------------------------- downstream
def furatena_ci_fast_tests(furatena: Path) -> list[str]:
    text = (furatena / "Makefile").read_text()
    m = re.search(r"^ci-fast:.*?(?=^[^\s\t#]|\Z)", text, re.DOTALL | re.MULTILINE)
    block = m.group(0) if m else ""
    paths = [
        tok if (tok.endswith(".py") or tok == "tests/stewards") else tok + ".py"
        for tok in re.findall(r"tests/[A-Za-z0-9_/]+", block)
    ]
    return sorted(set(paths))


def default_ref(repo: Path) -> str:
    """Prefer upstream/main (chirp's origin is a fork), else origin/main."""
    for ref in ("upstream/main", "origin/main"):
        p = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--verify", "--short", ref],
            capture_output=True,
            text=True,
        )
        if p.returncode == 0:
            return ref
    raise SystemExit(f"no upstream/main or origin/main in {repo}")


def downstream_run(rep: Report, name: str, repo: Path, test_cmd: list[str] | None) -> None:
    tmp = Path(tempfile.mkdtemp(prefix=f"verify-kida-{name}-"))
    wt = tmp / name
    try:
        ref = default_ref(repo)
        sha = subprocess.run(
            ["git", "-C", str(repo), "rev-parse", "--short", ref], capture_output=True, text=True
        ).stdout.strip()
        p = subprocess.run(
            ["git", "-C", str(repo), "worktree", "add", "--detach", str(wt), ref],
            capture_output=True,
            text=True,
        )
        if not rep.check(
            f"{name}: temporary worktree of {ref} created",
            p.returncode == 0,
            p.stderr.strip()[-200:],
        ):
            return
        p = subprocess.run(
            [UV, "sync", "--group", "dev"],
            cwd=wt,
            env=env_base(),
            capture_output=True,
            text=True,
            timeout=900,
        )
        if p.returncode != 0:
            rep.check(f"{name}: uv sync --group dev", False, snippet(p.stderr, 300))
            return
        p = subprocess.run(
            [UV, "pip", "install", "--python", ".venv/bin/python", "--no-deps", "-e", str(REPO)],
            cwd=wt,
            env=env_base(),
            capture_output=True,
            text=True,
            timeout=600,
        )
        if p.returncode != 0:
            rep.check(f"{name}: install this kida checkout", False, snippet(p.stderr, 300))
            return
        rc, out, err = run(
            [
                ".venv/bin/python",
                "-c",
                "import kida, sys; print(kida.__file__, kida.__version__, sys._is_gil_enabled())",
            ],
            wt,
        )
        rep.check(
            f"{name}: environment imports kida from this checkout",
            str(REPO) in out,
            out.strip() or snippet(err),
        )
        if test_cmd is None:
            tests = furatena_ci_fast_tests(wt)
            test_cmd = [
                "uv",
                "run",
                "--no-sync",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "-m",
                "not browser",
                *tests,
            ]
            label = f"{name} ci-fast pytest ({len(tests)} paths)"
        else:
            label = f"{name} test suite"
        t0 = time.time()
        rc, out, err = run(test_cmd, wt, timeout=2400)
        rep.save(f"{name}-tests.txt", out + err)
        rep.check(
            f"{label} passes against this kida",
            rc == 0,
            f"{name} {ref} {sha}: {pytest_summary(out, rc)}, {time.time() - t0:.0f}s",
        )
    finally:
        subprocess.run(
            ["git", "-C", str(repo), "worktree", "remove", "--force", str(wt)], capture_output=True
        )
        shutil.rmtree(tmp, ignore_errors=True)


def persona_downstream(rep: Report, chirp: Path | None, furatena: Path | None) -> None:
    rc, summary = pytest_run(
        [
            "tests/test_public_api_snapshot.py",
            "tests/test_public_api_classification.py",
            "tests/test_release_contract.py",
            "tests/test_public_diagnostics.py",
        ],
        rep.out / "kida-public-contract-tests.txt",
    )
    rep.check(
        "kida public API, classification, diagnostics, and release contract suites pass",
        rc == 0,
        summary,
    )
    if chirp is None:
        rep.notes.append("Chirp downstream run skipped (no --chirp path given).")
    else:
        downstream_run(
            rep,
            "chirp",
            chirp,
            [
                "uv",
                "run",
                "--no-sync",
                "pytest",
                "-q",
                "-p",
                "no:cacheprovider",
                "--tb=short",
                "-m",
                "not slow",
            ],
        )
    if furatena is None:
        rep.notes.append("Furatena downstream run skipped (no --furatena path given).")
    else:
        downstream_run(rep, "furatena", furatena, None)


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("persona", choices=["author", "integrator", "security", "downstream"])
    ap.add_argument(
        "--chirp", type=Path, default=None, help="path to a Chirp checkout (downstream only)"
    )
    ap.add_argument(
        "--furatena", type=Path, default=None, help="path to a Furatena checkout (downstream only)"
    )
    ap.add_argument("--run-id", default=dt.datetime.now().strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or REPO / ".verify-artifacts" / a.persona / a.run_id
    rep = Report(a.persona, out)
    if a.persona == "author":
        persona_author(rep)
    elif a.persona == "integrator":
        persona_integrator(rep)
    elif a.persona == "security":
        persona_security(rep)
    else:
        persona_downstream(rep, a.chirp, a.furatena)
    return rep.finish(git_sha())


if __name__ == "__main__":
    sys.exit(main())
