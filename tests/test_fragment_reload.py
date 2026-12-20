"""Inherited fragment resolution across edits."""

import pytest

from kida import DictLoader, Environment, TemplateRuntimeError


@pytest.mark.parametrize("clear", ["target", "templates", "all"])
async def test_inherited_fragments_follow_explicit_parent_invalidation(clear):
    sources = {
        "page": '{% extends "layout" %}',
        "layout": '{% extends "base" %}',
        "base": '{% let label = "old" %}{% block nav %}A{{ label }}{% end %}{% block removed %}{% end %}',
    }
    env = Environment(loader=DictLoader(sources), auto_reload=False)
    page = env.get_template("page")

    async def stream():
        return "".join([part async for part in page.render_block_stream_async("nav")])

    assert page.render_block("nav") == await stream() == "Aold"
    sources["base"] = (
        '{% let label = "new" %}{% block nav %}B{{ label }}{% end %}{% block added %}{% end %}'
    )
    assert page.render_block("nav") == "Aold"
    if clear == "target":
        env.clear_template_cache(["base"])
    elif clear == "templates":
        env.clear_template_cache()
    else:
        env.clear_cache()

    assert page.render() == page.render_block("nav") == await stream() == "Bnew"
    assert set(page.list_blocks()) == {"nav", "added"}
    assert page.render_with_blocks({"added": "!"}) == "Bnew!"
    with pytest.raises(TemplateRuntimeError, match="removed"):
        page.render_block("removed")


async def test_block_and_setup_resolve_same_parent_revision():
    sources = {"page": '{% extends "base" %}'}

    class EditingLoader(DictLoader):
        revision = 0

        def get_source(self, name):
            if name == "base":
                self.revision += 1
                n = self.revision
                return (
                    f'{{% let label = "{n}" %}}{{% block nav %}}{n}:{{{{ label }}}}{{% end %}}',
                    None,
                )
            return super().get_source(name)

    env = Environment(loader=EditingLoader(sources), auto_reload=True)
    page = env.get_template("page")
    for output in (
        page.render_block("nav"),
        "".join([part async for part in page.render_block_stream_async("nav")]),
    ):
        block, label = output.split(":")
        assert block == label


def test_inflight_fragment_does_not_pin_cleared_parent(monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    sources = {
        "page": '{% extends "base" %}',
        "base": '{% let title = "old" %}{% block nav %}A{{ title }}{% end %}',
    }
    env = Environment(loader=DictLoader(sources), auto_reload=False)
    page = env.get_template("page")
    resolved, resume = Event(), Event()
    original = page._inheritance_chain

    def pause_first_resolution():
        chain = original()
        if not resolved.is_set():
            resolved.set()
            assert resume.wait(5)
        return chain

    monkeypatch.setattr(page, "_inheritance_chain", pause_first_resolution)
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(page.render_block, "nav")
        try:
            assert resolved.wait(5)
            sources["base"] = '{% let title = "new" %}{% block nav %}B{{ title }}{% end %}'
            env.clear_template_cache(["base"])
            assert page.render_block("nav") == "Bnew"
        finally:
            resume.set()
        assert pending.result() == "Aold"
    assert page.render_block("nav") == page.render() == "Bnew"
