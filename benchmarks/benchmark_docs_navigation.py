"""Local docs render pilot. Requires a Furatena checkout and a Markdown tree.

Run with the same script, consumer revision and content for both Kida revisions.
Only Git blobs are read from the consumer. All template writes go to scratch.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
import os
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
    "catalog/_templates": (
        "layouts/fura_shell.html",
        "partials/head_meta.html",
        # Precompilation follows static includes even in inactive branches.
        "partials/agent_discovery.html",
        "partials/edition_lifecycle_banner.html",
        "partials/landing.html",
        "partials/locale_switcher.html",
        "partials/version_fallback_notice.html",
    ),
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


def make_env(roots, reload, overrides=None, *, bytecode_cache=False):
    loaders = [FileSystemLoader(root) for root in roots]
    if overrides is not None:
        loaders.insert(0, DictLoader(overrides))
    env = Environment(
        loader=ChoiceLoader(loaders),
        auto_reload=reload,
        bytecode_cache=bytecode_cache,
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


def tiny_control():
    """Repeat the two-template control with default render logging enabled."""
    env = Environment(
        loader=DictLoader({"p": '{% extends "base" %}', "base": "{% block one %}old{% end %}"}),
        auto_reload=False,
    )
    page = env.get_template("p")
    manifest = env.get_template_structure("p")
    assert manifest and manifest.block_names == ("one",)
    assert page.render_block("one") == "old"
    measure("tiny structure", lambda: env.get_template_structure("p"), 10000)
    measure("tiny fragment", lambda: page.render_block("one"), 5000)


def check_inheritance(roots, ctx):
    """Apply isolated author edits to the real Vanilla content block."""
    from kida.exceptions import UndefinedError

    home = "views/home.html"
    source = (roots[0] / home).read_text()
    files = {
        home: source.replace("<article>", '<article>{% include "./badge.html" %}'),
        "views/badge.html": "<b>{{ node.title }}</b>",
        "layouts/badge.html": "wrong layout",
    }
    env = make_env(roots, True, files)
    page = env.get_template(PAGE)
    content = page.render_block("content", ctx)
    rendered = page.render(ctx)
    relative = "<b>&lt;Title&gt;</b>" in content and content in rendered
    print("relative include matches", relative)

    async def collect_async():
        return [chunk async for chunk in page.render_stream_async(ctx)]

    def matches(chunks):
        return all(isinstance(chunk, str) for chunk in chunks) and "".join(chunks) == rendered

    sync_ok = matches(list(page.render_stream(ctx)))
    async_ok = matches(asyncio.run(collect_async()))
    print("stream matches", sync_ok, "async stream matches", async_ok)

    old = env.get_template_structure(PAGE)
    assert old and "content" in old.block_names
    files[home] = source.replace("block content", "block preview")
    current = env.get_template_structure(PAGE)
    assert current
    refreshed = (
        "preview" in current.block_names
        and "content" in current.block_names
        and current.block_hashes["content"] != old.block_hashes["content"]
    )
    print("manifest exposes preview and restored base content", refreshed)

    typo = source.replace("<article>", "<article>\n{{ node.titl }}")
    files[home] = typo
    line = typo.splitlines().index("{{ node.titl }}") + 1
    page = env.get_template(PAGE)
    locations = []
    for render in (lambda: page.render(ctx), lambda: page.render_block("content", ctx)):
        try:
            render()
        except UndefinedError as error:
            snippet = error.source_snippet
            matches_line = snippet is not None and (line, "{{ node.titl }}") in snippet.lines
            locations.append((error.template, error.lineno, error.suggestion, matches_line))
    print("typo locations", locations)
    return (
        relative
        and sync_ok
        and async_ok
        and refreshed
        and locations == [(home, line, "dict.title", True)] * 2
    )


def check_reload(roots, ctx):
    """Count warm I/O separately from timings and replay a metadata-preserving save."""
    from unittest.mock import patch

    env = make_env(roots, True)
    page = env.get_template(PAGE)

    def lang():
        return page.render_block("lang", html_lang="en", test_lang="fr")

    assert lang() == "en"
    before = env.get_template_structure(PAGE)
    assert before and "lang" in before.block_names and "html_lang" in before.dependencies
    for name, operation in (
        ("lang", lang),
        ("structure", lambda: env.get_template_structure(PAGE)),
    ):
        with (
            patch.object(Path, "resolve", autospec=True, side_effect=Path.resolve) as resolve,
            patch.object(Path, "stat", autospec=True, side_effect=Path.stat) as stat,
        ):
            operation()
        print(name, "resolutions", resolve.call_count, "stats", stat.call_count)

    shell = roots[0] / "shell.html"
    source = shell.read_text()
    pinned = shell.stat().st_mtime_ns + 2_000_000_000
    os.utime(shell, ns=(pinned, pinned))
    with patch.object(Path, "read_text", autospec=True, side_effect=Path.read_text) as reads:
        for _ in range(3):
            assert lang() == "en"
    print("reads across three fragments after touch", reads.call_count)
    measure("warm lang after touch", lang, 30)

    # Replace the file atomically while preserving both size and timestamp.
    # Use a separate environment so the previous touch cannot mask the bug.
    env = make_env(roots, True)
    page = env.get_template(PAGE)
    assert lang() == "en" and env.get_template_structure(PAGE) == before
    replacement = shell.with_suffix(".new")
    edited = source.replace("html_lang", "test_lang", 1)
    assert edited != source and len(edited) == len(source)
    replacement.write_text(edited)
    os.utime(replacement, ns=(pinned, pinned))
    try:
        replacement.replace(shell)
        fragment = lang()
        after = env.get_template_structure(PAGE)
        rendered = page.render(ctx, html_lang="en", test_lang="fr")
        matches = (
            fragment == "fr"
            and 'lang="fr"' in rendered
            and after is not None
            and "test_lang" in after.dependencies - before.dependencies
        )
        print("same-size replacement with pinned mtime", matches)
        return matches
    finally:
        shell.write_text(source)


def check_precompiled(roots, ctx):
    """Compare the complete precompiled inheritance tree with fresh compilation."""
    from kida.bytecode_cache import BytecodeCache

    env = make_env(roots, False)
    page = env.get_template(PAGE)
    with TemporaryDirectory() as tmp:
        cache = Path(tmp)
        report = env.precompile(names=[PAGE], cache=cache)
        assert report.ok, report
        runtime = make_env(roots, False, bytecode_cache=BytecodeCache(cache, readonly=True))
        sealed = runtime.get_template(PAGE)
        assert sealed.render(ctx) == page.render(ctx)
        assert sealed.render_block("page_root", ctx) == page.render_block("page_root", ctx)
        print("precompiled page and navigation match")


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
    check_precompiled(roots, ctx)
    inheritance_ok = check_inheritance(roots, ctx)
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
    reload_ok = check_reload(roots, ctx)
    if not inheritance_ok or not all(results) or not override or not reload_ok:
        raise SystemExit("Output, manifest or diagnostic mismatch")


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
    assert env.get_template(PAGE) is page
    measure("warm leaf load", lambda: env.get_template(PAGE), 1000 if reload else 30000)
    measure("warm full page", lambda: page.render(ctx), 20)
    # Isolate page and layout costs from the recursive navigation component.
    empty_ctx = dict(ctx, nav_items=[])
    empty = page.render(empty_ctx)
    assert "<li>" not in empty and page.render_block("content", empty_ctx) in empty
    print("empty nav html", hashlib.sha256(empty.encode()).hexdigest())
    measure("warm empty nav page", lambda: page.render(empty_ctx), 30)
    measure("warm page_root", lambda: page.render_block("page_root", ctx))
    measure("warm content", lambda: page.render_block("content", ctx), 20)
    manifest = env.get_template_structure(PAGE)
    assert manifest and set(manifest.block_names) == set(page.list_blocks())
    assert page.render_block("lang", html_lang="en") == "en"
    repetitions = 30 if reload else 2000
    measure("warm structure", lambda: env.get_template_structure(PAGE), repetitions)
    measure("warm lang", lambda: page.render_block("lang", html_lang="en"), repetitions)
    # Keep the page alive while its fourth-level language override changes.
    shell = roots[0] / "shell.html"
    original = shell.read_text()
    try:
        shell.write_text(original.replace("{% block lang %}", "{% block lang %}new-", 1))
        if not reload:
            env.clear_template_cache(["shell.html"])
        escaped = page.render_block("lang", html_lang="a&b")
        assert escaped == "new-a&amp;b" and f'lang="{escaped}"' in page.render(ctx, html_lang="a&b")
        updated = env.get_template_structure(PAGE)
        assert updated and updated.block_hashes["lang"] != manifest.block_hashes["lang"]
    finally:
        shell.write_text(original)
        env.clear_template_cache(["shell.html"])
    assert env.get_template_structure(PAGE) == manifest
    assert page.render_block("lang", html_lang="en") == "en"
    assert page.render(ctx) == full
    print("lang edit and restore match full page and manifest")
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
    tiny_control()
    logging.disable(logging.WARNING)
    with TemporaryDirectory() as tmp:
        pilot(*sample(args.furatena, args.content, revision, Path(tmp)))


if __name__ == "__main__":
    main()
