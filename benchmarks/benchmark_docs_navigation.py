"""Local docs render pilot. Requires a Furatena checkout and a Markdown tree.

Run with the same script, consumer revision and content for both Kida revisions.
Only Git blobs are read from the consumer. All template writes go to scratch.
"""

from __future__ import annotations

import argparse
import hashlib
import logging
import platform
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns

import kida
from kida import ChoiceLoader, DictLoader, Environment, FileSystemLoader, Markup

PAGE = "views/page.html"
FILES = {
    "themes/vanilla": (
        PAGE,
        "views/home.html",
        "layouts/base.html",
        "shell.html",
        "partials/nav.html",
    ),
    "catalog/_templates": ("layouts/fura_shell.html", "partials/head_meta.html"),
}


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()


def sample(root, content, revision, scratch):
    roots = []
    for directory, files in FILES.items():
        target = scratch / directory
        roots.append(target)
        for name in files:
            destination = target / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            source = subprocess.check_output(
                ["git", "-C", root, "show", f"{revision}:src/furatena/{directory}/{name}"]
            )
            destination.write_bytes(source)
    paths = sorted(p.relative_to(content) for p in content.rglob("*.md"))[:1024]
    if len(paths) != 1024:
        raise ValueError("Need at least 1024 Markdown paths")
    sections = {}
    for path in paths:
        group = path.parts[0]
        sections.setdefault(group, []).append(
            {"title": path.stem, "href": f"/{path.with_suffix('')}/", "active": False}
        )
    paths_nav = [
        {"title": group, "href": f"/{group}/", "active": False, "children": items, "open": True}
        for group, items in sections.items()
    ]
    first = paths_nav[0]["children"][0]
    first.update(title="<Link>", href="/a&b", active=True)
    return roots, paths_nav


def make_env(roots, reload, overrides=None):
    loaders = [FileSystemLoader(root) for root in roots]
    if overrides is not None:
        loaders.insert(0, DictLoader(overrides))
    env = Environment(
        loader=ChoiceLoader(loaders),
        auto_reload=reload,
        bytecode_cache=False,
    )
    env.filters["doc_body"] = lambda node: Markup("<p>trusted</p>")
    env.filters["boost_doc_links"] = lambda body: body
    return env


def measure(name, fn, repetitions=1):
    samples = []
    for _ in range(7):
        start = perf_counter_ns()
        for _ in range(repetitions):
            fn()
        samples.append((perf_counter_ns() - start) / repetitions / 1e6)
    print(f"{name:26} {median(samples):9.5f} ms")


def pilot(roots, nav):
    ctx = {
        "site_name": "Audit",
        "site_tagline": "Docs",
        "site_description": "Docs",
        "fura_presentation": lambda: {
            "content_digest": "test",
            "layout": {"id": "a", "version": "1", "source": "s"},
            "skin": None,
        },
        "fura_brand": lambda: None,
        "fura_asset_release": lambda: "0",
        "docs_stylesheets": lambda: (),
        "node": {"title": "<Title>", "description": "Desc"},
        "nav_items": nav,
    }
    results = [run_mode(roots, nav, ctx, reload) for reload in (False, True)]

    # Higher-priority virtual overrides must win even when the cached file
    # has not changed. Check the actual navigation include in both modes.
    overrides = {}
    env = make_env(roots, True, overrides)
    page = env.get_template(PAGE)
    assert "&lt;Link&gt;" in page.render(ctx)
    overrides["partials/nav.html"] = "<li>override</li>"
    override = "<li>override</li>" in page.render_block(
        "page_root", ctx
    ) and "<li>override</li>" in page.render(ctx)
    print("memory override visible", override)
    if not all(results) or not override:
        raise SystemExit("Stale output detected")


def run_mode(roots, nav, ctx, reload):
    env = make_env(roots, reload)
    page = env.get_template(PAGE)
    full = page.render(ctx)
    assert full.count("<li>") == 1024 + len(nav)
    assert "&lt;Link&gt;" in full and 'href="/a&amp;b"' in full
    assert "&lt;Title&gt;" in full and "<p>trusted</p>" in full
    for name in ("page_root", "content"):
        fragment = page.render_block(name, ctx)
        assert fragment and fragment in full
    print(
        "reload",
        reload,
        "sections",
        len(nav),
        "html",
        hashlib.sha256(full.encode()).hexdigest(),
    )

    def pair(i):
        local = dict(ctx, node={"title": f"<doc{i}>", "description": "Desc"})
        output = page.render(local)
        fragment = page.render_block("content", local)
        assert f"&lt;doc{i}&gt;" in fragment and fragment in output

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(pair, range(2)))
        measure("two concurrent page pairs", lambda: list(pool.map(pair, range(2))))
    measure("cold env + leaf load", lambda: make_env(roots, reload).get_template(PAGE))
    measure("cold env + full page", lambda: make_env(roots, reload).get_template(PAGE).render(ctx))
    measure("warm leaf load", lambda: env.get_template(PAGE), 100)
    measure("warm full page", lambda: page.render(ctx))
    measure("warm page_root", lambda: page.render_block("page_root", ctx))
    measure("warm content", lambda: page.render_block("content", ctx), 20)
    consistent = True
    for target, block, text in (
        ("partials/nav.html", "page_root", "<li>"),
        ("views/home.html", "content", "<article>"),
    ):
        file = roots[0] / target
        original = file.read_text()
        elapsed = []
        matches = []
        for i in range(1, 8):
            marker = "<!--edit" + "!" * i + "-->"
            file.write_text(original.replace(text, text + marker, 1))
            start = perf_counter_ns()
            if not reload:
                env.clear_template_cache([target])
            current = env.get_template(PAGE)
            fragment = current.render_block(block, ctx)
            elapsed.append((perf_counter_ns() - start) / 1e6)
            output = current.render(ctx)
            assert marker in output
            matches.append(marker in fragment and fragment in output)
        print(
            target,
            "edit -> fragment ms",
            round(median(elapsed), 5),
            "matches",
            sum(matches),
            "/ 7",
        )
        consistent = consistent and all(matches)
        file.write_text(original)
        env.clear_template_cache([target])
    return consistent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("furatena", type=Path)
    parser.add_argument("content", type=Path)
    parser.add_argument("--revision", required=True)
    args = parser.parse_args()
    revision = git(args.furatena, "rev-parse", "--verify", f"{args.revision}^{{commit}}")
    print(platform.platform(), sys.version, "GIL", sys._is_gil_enabled())
    repo = Path(kida.__file__).resolve().parents[2]
    print(
        "Kida",
        kida.__file__,
        git(repo, "rev-parse", "HEAD") if (repo / ".git").exists() else "source export",
    )
    print("Furatena", revision)
    logging.disable(logging.WARNING)
    with TemporaryDirectory() as tmp:
        pilot(*sample(args.furatena, args.content, revision, Path(tmp)))


if __name__ == "__main__":
    main()
