"""Filesystem checks last for one inheritance lookup and one compiled revision."""

from collections import Counter
from pathlib import Path

import pytest

from kida import ChoiceLoader, DictLoader, Environment, FileSystemLoader


def make_tree(root):
    theme, fallback = root / "theme", root / "fallback"
    theme.mkdir()
    fallback.mkdir()
    (theme / "page").write_text('{% extends "middle" %}')
    (theme / "middle").write_text('{% extends "./layout" %}')
    (theme / "layout").write_text('{% extends "base" %}')
    (fallback / "base").write_text("{% block title %}old{% end %}")
    return theme, fallback


def make_env(theme, fallback, choice):
    loader = (
        ChoiceLoader([FileSystemLoader(theme), FileSystemLoader(fallback)])
        if choice
        else FileSystemLoader([theme, fallback])
    )
    return Environment(loader=loader, bytecode_cache=False)


@pytest.mark.parametrize("choice", [False, True])
@pytest.mark.parametrize("structure", [False, True])
def test_warm_chain_probes_each_candidate_once(tmp_path, monkeypatch, choice, structure):
    theme, fallback = make_tree(tmp_path)
    env = make_env(theme, fallback, choice)
    # Prime in ancestor order so transitive validation covers every edge.
    for name in ("base", "layout", "middle"):
        env.get_template(name)
    page = env.get_template("page")
    report = env.get_template_structure("page")
    assert report and report.block_names == ("title",)
    assert page.render_block("title") == "old"
    paths = [theme / "middle", theme / "layout", theme / "base", fallback / "base"]
    if structure:
        paths.append(theme / "page")

    calls = Counter()
    stat = Path.stat

    def record(path, **kwargs):
        if path in paths:
            calls[path] += 1
        return stat(path, **kwargs)

    monkeypatch.setattr(Path, "stat", record)
    for _ in range(2):
        calls.clear()
        if structure:
            assert env.get_template_structure("page") is report
        else:
            assert page.render_block("title") == "old"
        assert calls == Counter(paths)


def test_reload_rechecks_winner_and_dependencies_on_every_lookup(tmp_path):
    theme, fallback = make_tree(tmp_path)
    env = Environment(
        loader=ChoiceLoader([FileSystemLoader(theme), FileSystemLoader(fallback)]),
        bytecode_cache=False,
    )
    page = env.get_template("page")
    first = env.get_template_structure("page")
    assert first and page.render_block("title") == "old"
    (theme / "base").write_text("{% block title %}{{ value }}{% end %}")
    assert page.render_block("title", value="<new>") == "&lt;new&gt;"
    second = env.get_template_structure("page")
    assert second and second.dependencies == {"value"}
    (theme / "base").unlink()
    assert env.get_template_structure("page") == first
    assert page.render_block("title") == "old"
    (fallback / "base").write_text("{% block title %}updated{% end %}")
    assert page.render_block("title") == "updated"
    assert env.get_template_structure("page").block_hashes != first.block_hashes


def test_dynamic_loader_before_files_is_consulted_each_time(tmp_path):
    theme, fallback = make_tree(tmp_path)
    mapping = {}
    env = Environment(
        loader=ChoiceLoader([DictLoader(mapping), FileSystemLoader([theme, fallback])]),
        bytecode_cache=False,
    )
    page = env.get_template("page")
    assert page.render_block("title") == "old"
    mapping["base"] = "{% block title %}memory{% end %}"
    assert page.render_block("title") == "memory"
    del mapping["base"]
    assert page.render_block("title") == "old"


@pytest.mark.parametrize("choice", [False, True])
def test_identical_save_is_hashed_once_then_replacement_is_seen(tmp_path, monkeypatch, choice):
    import os

    theme, fallback = make_tree(tmp_path)
    env = make_env(theme, fallback, choice)
    page = env.get_template("page")
    assert page.render_block("title") == "old"
    base = fallback / "base"
    pinned = base.stat().st_mtime_ns + 2_000_000_000
    os.utime(base, ns=(pinned, pinned))
    reads = []
    read_text = Path.read_text

    def record(path, *args, **kwargs):
        if path == base:
            reads.append(path)
        return read_text(path, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", record)
    for _ in range(3):
        assert page.render_block("title") == "old"
    assert reads == [base]

    replacement = fallback / "replacement"
    replacement.write_text("{% block title %}new{% end %}")
    os.utime(replacement, ns=(pinned, pinned))
    replacement.replace(base)
    assert page.render_block("title") == "new"


@pytest.mark.parametrize("choice", [False, True])
def test_replacement_after_source_read_does_not_validate_old_code(tmp_path, monkeypatch, choice):
    theme, fallback = make_tree(tmp_path)
    env = make_env(theme, fallback, choice)
    read_text = Path.read_text

    def edit_after_read(path, *args, **kwargs):
        source = read_text(path, *args, **kwargs)
        if path == fallback / "base":
            path.write_text("replacement")
        return source

    with monkeypatch.context() as patch:
        patch.setattr(Path, "read_text", edit_after_read)
        assert env.get_template("base").render() == "old"
    assert env.get_template("base").render() == "replacement"
