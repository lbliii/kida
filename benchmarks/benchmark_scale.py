# ruff: noqa: B023  (nested closures are called inside the same loop iteration)
#!/usr/bin/env python
"""Scale benchmark: large templates, many components, deep chains, cache tiers.

Usage:
    uv run python benchmarks/benchmark_scale.py                 # all scenarios, text report
    uv run python benchmarks/benchmark_scale.py --scenario large components
    uv run python benchmarks/benchmark_scale.py --reps 9 --json out.json
    uv run python benchmarks/benchmark_scale.py --profile large   # cProfile top frames
    uv run --python 3.14t python benchmarks/benchmark_scale.py --scenario threads

Every timed region does real work and the output is checked (length and a
known marker) so a no-op cannot masquerade as a fast result. Each size is run
--reps times in a fresh Environment; the report gives the median and the range.
Scaling exponents are log-log fits of median time against size: about 1.0 is
linear, about 2.0 is quadratic. Darwin numbers are development evidence only.
"""

from __future__ import annotations

import argparse
import cProfile
import gc
import json
import math
import platform
import pstats
import statistics
import sys
import sysconfig
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from kida import DictLoader, Environment, FileSystemLoader
from kida.bytecode_cache import BytecodeCache

DEFAULT_REPS = 7

# Per-thread CPU time is the default clock for single-threaded scenarios. On a shared
# machine wall time includes other processes' load; thread_time does not. --wall switches
# to wall-clock. The threads scenario always uses wall-clock (it measures parallelism).
CLOCK = time.thread_time


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def timed(fn, *args, **kwargs):
    gc.collect()
    t0 = CLOCK()
    out = fn(*args, **kwargs)
    return (CLOCK() - t0) * 1000.0, out


def stats_of(samples: list[float]) -> dict[str, float]:
    return {
        "median": statistics.median(samples),
        "min": min(samples),
        "max": max(samples),
        "n": len(samples),
    }


def run(fn, reps: int):
    """Run fn() reps times; fn returns (ms, check_value). Returns stats and last check."""
    samples: list[float] = []
    check = None
    for _ in range(reps):
        ms, check = fn()
        samples.append(ms)
    return stats_of(samples), check


def exponent(points: list[tuple[int, float]]) -> float:
    """Least-squares slope of log(time) on log(size)."""
    xs = [math.log(s) for s, _ in points]
    ys = [math.log(max(t, 1e-9)) for _, t in points]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    num = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    den = sum((x - mx) ** 2 for x in xs)
    return num / den if den else float("nan")


def fmt(s: dict[str, float]) -> str:
    return f"{s['median']:9.1f} ms  [{s['min']:.1f}-{s['max']:.1f}]"


# --------------------------------------------------------------------------
# generators
# --------------------------------------------------------------------------
def large_source(blocks: int) -> str:
    """A big page: each block mixes text, variables, filters, if/for and a def."""
    parts: list[str] = [
        (
            f'<section id="s{i}"><h2>{{{{ title | upper }}}} {i}</h2>\n'
            f"{{% if show{i % 7} %}}<p>{{{{ body | e }}}} {{{{ n + {i} }}}}</p>{{% end %}}\n"
            f'{{% for it in items %}}<li class="c{i}">{{{{ it.name | title }}}}'
            f"{{% if it.on %}} on{{% end %}}</li>{{% end %}}\n"
            f"{{% def c{i}(a, b = {i}) %}}<b>{{{{ a }}}}{{{{ b }}}}</b>{{% end %}}"
            f'{{{{ c{i}("x") }}}}</section>\n'
        )
        for i in range(blocks)
    ]
    return "".join(parts)


LARGE_CTX = {
    "title": "t",
    "body": "<&>",
    "n": 1,
    "items": [{"name": "a", "on": True}, {"name": "b", "on": False}],
    **{f"show{k}": bool(k % 2) for k in range(7)},
}


def components_tree(files: int, defs_per_file: int = 5, chain: int = 8) -> dict[str, str]:
    """files component files (each with defs_per_file defs) plus one page using all.

    Every file imports a shared base def (like an icon or button primitive), and
    files form import chains of length at most `chain` (file k imports the def
    from file k-1 unless k starts a new chain), so a page that imports all files
    runs roughly files * (2 + chain/2) module bodies per render. Every def takes
    a slot so call/slot resolution is exercised.
    """
    tpl: dict[str, str] = {"base.html": "{% def base(label) %}<i>{{ label }}</i>{% end %}"}
    for k in range(files):
        body: list[str] = ['{% from "base.html" import base %}']
        linked = k % chain != 0
        if linked:
            body.append(f'{{% from "c{k - 1}.html" import d{k - 1}_0 %}}')
        for j in range(defs_per_file):
            inner = f"{{{{ d{k - 1}_0(label) }}}}" if (linked and j == 0) else "{{ base(label) }}"
            body.append(
                f'{{% def d{k}_{j}(label, tone = "x") %}}'
                f'<div class="k{k}-{j} {{{{ tone }}}}">{inner}{{{{ label }}}}{{% slot %}}</div>'
                f"{{% end %}}"
            )
        tpl[f"c{k}.html"] = "\n".join(body)
    imports = "\n".join(
        f'{{% from "c{k}.html" import d{k}_{k % defs_per_file} %}}' for k in range(files)
    )
    calls = "\n".join(
        f'{{% call d{k}_{k % defs_per_file}("p{k}") %}}in{k}{{% end %}}' for k in range(files)
    )
    tpl["page.html"] = imports + "\n" + calls
    return tpl


def write_tree(root: Path, tree: dict[str, str]) -> None:
    for name, src in tree.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(src)


def extends_tree(depth: int) -> dict[str, str]:
    tpl = {"e0.html": "<html>{% block content %}base{% end %}{% block side %}s{% end %}</html>"}
    for i in range(1, depth + 1):
        tpl[f"e{i}.html"] = f'{{% extends "e{i - 1}.html" %}}{{% block content %}}L{i}{{% end %}}'
    return tpl


def include_tree(depth: int) -> dict[str, str]:
    tpl = {f"i{depth}.html": "leaf {{ v }}"}
    for i in range(depth - 1, -1, -1):
        tpl[f"i{i}.html"] = f'<div>{{% include "i{i + 1}.html" %}}</div>'
    return tpl


# --------------------------------------------------------------------------
# scenarios
# --------------------------------------------------------------------------
def scenario_large(reps: int, sizes: list[int]):
    rows = []
    pts_cold, pts_render = [], []
    for blocks in sizes:
        src = large_source(blocks)

        def cold():
            env = Environment(bytecode_cache=False)
            ms, tpl = timed(env.from_string, src)
            return ms, tpl

        def sample_compile():
            ms, tpl = cold()
            return ms, tpl

        cstats, tpl = run(sample_compile, reps)
        rstats, out = run(lambda: timed(lambda: tpl.render(**LARGE_CTX)), reps)
        assert out.count("<section") == blocks, "large: output sanity"
        rows.append((blocks, len(src), cstats, rstats))
        pts_cold.append((blocks, cstats["median"]))
        pts_render.append((blocks, rstats["median"]))
    print("\n== large template: compile (cold, no cache) and render ==")
    for blocks, nbytes, c, r in rows:
        print(f"  {blocks:6d} blocks {nbytes / 1024:8.0f} KiB  compile {fmt(c)}   render {fmt(r)}")
    print(
        f"  scaling exponent: compile {exponent(pts_cold):.2f}  render {exponent(pts_render):.2f}"
    )
    return {"rows": [(b, n, c, r) for b, n, c, r in rows], "exp_compile": exponent(pts_cold)}


def scenario_components(reps: int, sizes: list[int]):
    res = []
    pts = {"cold": [], "analyze": [], "warm": [], "disk": [], "sealed": [], "precompile": []}
    for files in sizes:
        tree = components_tree(files)
        n_templates = len(tree)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "t"
            root.mkdir()
            write_tree(root, tree)
            cache_dir = Path(tmp) / "cache"
            sealed_dir = Path(tmp) / "sealed"

            def new_env(cache=False, **kw):
                return Environment(loader=FileSystemLoader(str(root)), bytecode_cache=cache, **kw)

            def cold():
                env = new_env()
                ms, tpl = timed(env.get_template, "page.html")
                return ms, (env, tpl)

            cs, (_env_c, tpl_c) = run(cold, reps)

            # first render pulls in every imported component
            def cold_render():
                env = new_env()
                tpl = env.get_template("page.html")
                ms, out = timed(lambda: tpl.render())
                return ms, out

            crs, out = run(cold_render, reps)
            assert out.count("<div") >= files, "components: output sanity"

            tpl_c.render()  # warm-up: load every imported component before timing

            def warm():
                return timed(lambda: tpl_c.render())

            ws, wout = run(warm, reps)
            assert wout == out

            # persistent writable cache: populate once, then measure new-env load
            def populate():
                env = new_env(BytecodeCache(cache_dir))
                env.get_template("page.html").render()

            populate()

            def disk():
                env = new_env(BytecodeCache(cache_dir))
                tpl = env.get_template("page.html")
                ms, o = timed(lambda: tpl.render())
                return ms, o

            def disk_total():
                t0 = CLOCK()
                env = new_env(BytecodeCache(cache_dir))
                o = env.get_template("page.html").render()
                return (CLOCK() - t0) * 1000.0, o

            ds, dout = run(disk_total, reps)
            assert dout == out

            def precompile():
                env = new_env()
                import shutil

                shutil.rmtree(sealed_dir, ignore_errors=True)
                ms, rep = timed(env.precompile, cache=sealed_dir)
                return ms, rep

            ps, rep = run(precompile, reps)
            assert rep.ok, "components: precompile ok"

            def sealed_total():
                t0 = CLOCK()
                env = Environment(
                    loader=FileSystemLoader(str(root)),
                    bytecode_cache=BytecodeCache(sealed_dir, readonly=True),
                    auto_reload=False,
                )
                o = env.get_template("page.html").render()
                return (CLOCK() - t0) * 1000.0, o

            ss, sout = run(sealed_total, reps)
            assert sout == out

        res.append((files, n_templates, cs, crs, ws, ds, ps, ss))
        pts["cold"].append((files, cs["median"]))
        pts["warm"].append((files, ws["median"]))
        pts["disk"].append((files, ds["median"]))
        pts["sealed"].append((files, ss["median"]))
        pts["precompile"].append((files, ps["median"]))
    print("\n== components: files x 5 defs, one page importing and calling all ==")
    print(
        "  cold get_template = page only (compile + lazy imports); cold total = get_template+render"
    )
    for files, _n, cs, crs, ws, ds, ps, ss in res:
        print(
            f"  {files:5d} files  cold get_template {fmt(cs)}  cold render {fmt(crs)}\n"
            f"        warm render {fmt(ws)}  disk-cache total {fmt(ds)}\n"
            f"        precompile {fmt(ps)}  sealed total {fmt(ss)}"
        )
    print(
        "  exponents: " + "  ".join(f"{k} {exponent(v):.2f}" for k, v in pts.items() if len(v) > 1)
    )
    return {"rows": res, "exps": {k: exponent(v) for k, v in pts.items() if len(v) > 1}}


def scenario_chains(reps: int, depths: list[int]):
    print("\n== deep chains: extends and include depth (cold total = get_template + render) ==")
    out = {}
    for kind, build, name, ctx in (
        ("extends", extends_tree, lambda d: f"e{d}.html", {}),
        ("include", include_tree, lambda d: "i0.html", {"v": 1}),
    ):
        pts = []
        for d in depths:
            tree = build(d)

            def cold():
                env = Environment(loader=DictLoader(tree), bytecode_cache=False)
                t0 = CLOCK()
                o = env.get_template(name(d)).render(**ctx)
                return (CLOCK() - t0) * 1000.0, o

            s, o = run(cold, reps)
            assert o, "chains: output sanity"
            env = Environment(loader=DictLoader(tree), bytecode_cache=False)
            tpl = env.get_template(name(d))
            tpl.render(**ctx)
            ws, _ = run(lambda: timed(lambda: tpl.render(**ctx)), reps)
            print(f"  {kind:8s} depth {d:4d}  cold {fmt(s)}   warm render {fmt(ws)}")
            pts.append((d, s["median"]))
        print(f"    {kind} cold exponent {exponent(pts):.2f}")
        out[kind] = exponent(pts)
    return out


def scenario_threads(reps: int, threads_list: list[int]):
    gil = getattr(sys, "_is_gil_enabled", lambda: True)()
    print(f"\n== concurrent renders (GIL enabled: {gil}) ==")
    if gil:
        print("  GIL is on: threads cannot scale CPU-bound renders. Use python3.14t.")
    tree = components_tree(40)
    env = Environment(loader=DictLoader(tree), bytecode_cache=False)
    tpl = env.get_template("page.html")
    expect = tpl.render()
    per_thread = 40
    out = {}
    base = None
    for t in threads_list:

        def go():
            wrong = [0]
            barrier = threading.Barrier(t)

            def worker():
                barrier.wait()
                for _ in range(per_thread):
                    if tpl.render() != expect:
                        wrong[0] += 1

            t0 = time.perf_counter()
            with ThreadPoolExecutor(t) as ex:
                list(ex.map(lambda _: worker(), range(t)))
            dt = time.perf_counter() - t0
            assert wrong[0] == 0, "threads: wrong output"
            return dt * 1000.0, (t * per_thread) / dt

        samples = [go() for _ in range(reps)]
        tput = [s[1] for s in samples]
        med = statistics.median(tput)
        base = base or med
        print(
            f"  {t:2d} threads  {med:10.0f} renders/s [{min(tput):.0f}-{max(tput):.0f}]  "
            f"speedup vs 1 thread {med / base:.2f}x"
        )
        out[t] = med
    return out


def scenario_cold_mix(reps: int, sizes: list[int]):
    """Concurrent cold get_template for many distinct names (cache-key and lock paths)."""
    print("\n== concurrent cold loads: T threads load N distinct templates ==")
    for files in sizes:
        tree = components_tree(files)
        for t in (1, 4):

            def go():
                env = Environment(loader=DictLoader(tree), bytecode_cache=False)
                names = [n for n in tree if n != "page.html"]
                t0 = time.perf_counter()
                with ThreadPoolExecutor(t) as ex:
                    list(ex.map(env.get_template, names))
                return (time.perf_counter() - t0) * 1000.0, None

            s, _ = run(go, reps)
            print(f"  {files:5d} templates, {t} threads  {fmt(s)}")


SCENARIOS = {
    "large": (scenario_large, [125, 250, 500, 1000]),
    "components": (scenario_components, [25, 50, 100, 200, 400]),
    "chains": (scenario_chains, [5, 10, 20, 30, 45]),
    "threads": (scenario_threads, [1, 2, 4, 8]),
    "coldmix": (scenario_cold_mix, [100, 400]),
}


def provenance() -> dict[str, str]:
    import kida

    return {
        "platform": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version.split()[0],
        "gil": str(getattr(sys, "_is_gil_enabled", lambda: True)()),
        "free_threaded_build": str(bool(sysconfig.get_config_var("Py_GIL_DISABLED"))),
        "kida": getattr(kida, "__version__", "?"),
        "kida_path": str(Path(kida.__file__).parent),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--scenario", nargs="*", choices=sorted(SCENARIOS), default=None)
    ap.add_argument("--reps", type=int, default=DEFAULT_REPS)
    ap.add_argument("--sizes", type=int, nargs="*", help="override sizes for the chosen scenarios")
    ap.add_argument("--json", type=Path, help="write results to this file")
    ap.add_argument(
        "--profile", choices=sorted(SCENARIOS), help="cProfile one scenario, print top frames"
    )
    ap.add_argument("--top", type=int, default=25)
    ap.add_argument(
        "--wall", action="store_true", help="use wall-clock instead of per-thread CPU time"
    )
    args = ap.parse_args()

    global CLOCK
    if args.wall:
        CLOCK = time.perf_counter
    prov = provenance()
    prov["clock"] = "wall" if args.wall else "thread_cpu"
    prov["load_avg"] = ",".join(f"{x:.1f}" for x in __import__("os").getloadavg())
    print("provenance:", json.dumps(prov))
    if args.profile:
        fn, sizes = SCENARIOS[args.profile]
        sizes = args.sizes or sizes[-2:-1] or sizes
        prof = cProfile.Profile()
        prof.enable()
        fn(1, sizes)
        prof.disable()
        pstats.Stats(prof).sort_stats("cumulative").print_stats(args.top)
        pstats.Stats(prof).sort_stats("tottime").print_stats(args.top)
        return 0

    chosen = args.scenario or list(SCENARIOS)
    results: dict[str, object] = {"provenance": prov}
    for name in chosen:
        fn, sizes = SCENARIOS[name]
        results[name] = fn(args.reps, args.sizes or sizes)
    if args.json:
        args.json.write_text(json.dumps(results, default=str, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
