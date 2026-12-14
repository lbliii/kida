"""Filesystem cache checks overlap without permitting stale cache publication."""

from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event, local
from typing import TYPE_CHECKING

from kida import Environment, FileSystemLoader

if TYPE_CHECKING:
    import pytest


def test_concurrent_includes_overlap_freshness_checks(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = tmp_path / "card.html"
    card.write_text("<p>{{ name }}</p>")
    (tmp_path / "page.html").write_text('{% include "card.html" %}')
    env = Environment(loader=FileSystemLoader(tmp_path), bytecode_cache=False)
    page = env.get_template("page.html")
    assert page.render(name="warm") == "<p>warm</p>"

    overlapped = Event()
    barrier = Barrier(4, action=overlapped.set, timeout=5)
    worker = local()
    stat = Path.stat

    def sync_stat(path, **kwargs):
        if path == card and not getattr(worker, "checked", False):
            worker.checked = True
            barrier.wait()
        return stat(path, **kwargs)

    monkeypatch.setattr(Path, "stat", sync_stat)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(page.render, name=f"<{index}>") for index in range(4)]
        assert [future.result() for future in futures] == [
            f"<p>&lt;{index}&gt;</p>" for index in range(4)
        ]
    assert overlapped.is_set()


def test_replacement_during_stat_discards_old_probe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    card = tmp_path / "card.html"
    card.write_text("old")
    env = Environment(loader=FileSystemLoader(tmp_path), bytecode_cache=False)
    original = env.get_template("card.html")
    entered, resume = Event(), Event()
    stat = Path.stat

    def paused_stat(path, **kwargs):
        result = stat(path, **kwargs)
        if path == card and not entered.is_set():
            entered.set()
            assert resume.wait(5)
        return result

    pinned = card.stat().st_mtime_ns
    monkeypatch.setattr(Path, "stat", paused_stat)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(env.get_template, "card.html")
        try:
            assert entered.wait(5)
            # Deliberately preserve size and mtime. Only identity distinguishes
            # this new publication from the in-flight lookup's old template.
            card.write_text("new")
            os.utime(card, ns=(pinned, pinned))
            env.clear_template_cache(["card.html"])
            replacement = env.get_template("card.html")
        finally:
            resume.set()
        assert future.result() is replacement
    assert replacement is not original
    assert replacement.render() == "new"


def test_custom_filesystem_resolver_still_controls_reload(tmp_path: Path) -> None:
    class Loader(FileSystemLoader):
        def resolve_filename(self, name: str) -> str | None:
            return str(tmp_path / "new.html")

        def get_source(self, name: str) -> tuple[str, str]:
            if (tmp_path / "new.html").exists():
                return super().get_source("new.html")
            return super().get_source(name)

    (tmp_path / "old.html").write_text("original")
    env = Environment(loader=Loader(tmp_path), bytecode_cache=False)
    assert env.get_template("old.html").render() == "original"
    (tmp_path / "new.html").write_text("replacement")
    assert env.get_template("old.html").render() == "replacement"


def test_reload_probe_preserves_cache_accounting_and_requires_source_hash(tmp_path: Path) -> None:
    (tmp_path / "card.html").write_text("example")
    env = Environment(loader=FileSystemLoader(tmp_path), bytecode_cache=False)
    card = env.get_template("card.html")
    stats = env.cache_info()["template"]
    assert (stats["misses"], stats["hits"]) == (1, 0)
    assert env.get_template("card.html") is card
    stats = env.cache_info()["template"]
    # A filesystem hit traditionally reads the entry twice, once in
    # get_template and once in the stale check.
    assert (stats["misses"], stats["hits"]) == (1, 2)
    with env._cache_lock:
        del env._template_hashes["card.html"]
    assert env.get_template("card.html") is not card


def test_dependency_probe_failure_uses_reload_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "card.html").write_text("example")
    env = Environment(loader=FileSystemLoader(tmp_path), bytecode_cache=False)
    original = env.get_template("card.html")

    def failing_dependency_check(self, name):
        raise OSError("unavailable")

    monkeypatch.setattr(Environment, "_dependencies_changed", failing_dependency_check)
    replacement = env.get_template("card.html")
    assert replacement is not original
    assert replacement.render() == "example"
