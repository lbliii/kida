"""A block keeps its source whether selected by a page or by a fragment."""

import pytest

from kida import DictLoader, Environment
from kida.exceptions import UndefinedError


@pytest.mark.parametrize("owner", ["page", "layout", "base"])
@pytest.mark.parametrize(
    "surface", ["page", "fragment", "overrides", "stream", "async", "async_block"]
)
async def test_inherited_typo_reports_definition(owner, surface):
    files = {
        "page": '{% extends "layout" %}',
        "layout": '{% extends "base" %}',
        "base": "header\n{% block outer %}\n{% block body %}default{% end %}\n{% end %}",
    }
    block = "{% block body %}\n{{ node.titl }}\n{% end %}"
    if owner == "base":
        files[owner] = files[owner].replace("{% block body %}default{% end %}", block)
    else:
        files[owner] += "\n" + block
    env = Environment(loader=DictLoader(files))
    page = env.get_template("page")
    ctx = {"node": {"title": "Docs"}}
    with pytest.raises(UndefinedError) as caught:
        if surface == "page":
            page.render(ctx)
        elif surface == "fragment":
            page.render_block("outer", ctx)
        elif surface == "overrides":
            page.render_with_blocks({}, ctx)
        elif surface == "stream":
            list(page.render_stream(ctx))
        elif surface == "async":
            _ = [s async for s in page.render_stream_async(ctx)]
        else:
            _ = [s async for s in page.render_block_stream_async("body", ctx)]
    diagnostic = caught.value.to_diagnostic()
    line = files[owner].splitlines().index("{{ node.titl }}") + 1
    assert diagnostic.location.template == owner
    assert diagnostic.location.line == line
    assert diagnostic.suggestion == "dict.title"
    assert (line, "{{ node.titl }}") in caught.value.source_snippet.lines


def test_return_from_child_restores_layout_source():
    files = {
        "base": "{% block content %}{% end %}\n{{ missing }}",
        "page": '{% extends "base" %}{% block content %}{{ title }}{% end %}',
    }
    env = Environment(loader=DictLoader(files))
    with pytest.raises(UndefinedError) as caught:
        env.get_template("page").render(title="Docs")
    assert (caught.value.template, caught.value.lineno) == ("base", 2)


def test_parent_setup_uses_own_source():
    files = {
        "base": "\n{% let title = node.titl %}\n{% block content %}{{ title }}{% end %}",
        "page": '{% extends "base" %}',
    }
    env = Environment(loader=DictLoader(files))
    with pytest.raises(UndefinedError) as caught:
        env.get_template("page").render_block("content", node={"title": "Docs"})
    assert (caught.value.template, caught.value.lineno) == ("base", 2)


def test_generic_error_survives_layout_unwinding():
    from kida import TemplateRuntimeError

    files = {
        "page": '{% extends "layout" %}',
        "layout": '{% extends "base" %}\n{% block body %}\n{{ 1 / zero }}\n{% end %}',
        "base": "<main>{% block body %}default{% end %}</main>",
    }
    env = Environment(loader=DictLoader(files))
    page = env.get_template("page")
    for render in (
        lambda: page.render(zero=0),
        lambda: page.render_block("body", zero=0),
        lambda: list(page.render_stream(zero=0)),
    ):
        with pytest.raises(TemplateRuntimeError) as caught:
            render()
        assert (caught.value.template_name, caught.value.lineno) == ("layout", 3)
        assert (3, "{{ 1 / zero }}") in caught.value.source_snippet.lines


def test_parent_fallback_still_receives_original_exception():
    files = {
        "base": "{% try %}{% block body %}{% end %}{% fallback err %}{{ err.type }}{% end %}",
        "page": '{% extends "base" %}{% block body %}{{ broken() }}{% end %}',
    }
    env = Environment(loader=DictLoader(files))

    def broken():
        raise ValueError("bad input")

    assert env.get_template("page").render(broken=broken) == "ValueError"


def test_early_async_close_of_inherited_stream():
    import asyncio

    files = {
        "page": '{% extends "layout" %}',
        "layout": '{% extends "base" %}{% block body %}{% include "./part" %}{% end %}',
        "base": "{% block body %}{% end %}",
        "part": "{{ title }}",
    }
    env = Environment(loader=DictLoader(files))
    page = env.get_template("page")
    errors = []

    async def read_one():
        asyncio.get_running_loop().set_exception_handler(lambda loop, event: errors.append(event))
        for stream in (
            page.render_stream_async(title="Docs"),
            page.render_block_stream_async("body", title="Docs"),
        ):
            assert await anext(stream) == "Docs"
            await stream.aclose()

    # asyncio.run finalizes any suspended nested generators in separate tasks.
    asyncio.run(read_one())
    assert not errors


def test_standalone_inherited_block_needs_only_one_render_context(monkeypatch):
    from kida.render_capture import captured_render
    from kida.render_context import get_render_context, render_context
    from kida.template.render_helpers import BlockSource

    files = {
        "page": '{% extends "layout" %}',
        "layout": '{% extends "base" %}{% block title %}{{ owner() }} {{ title }}{% end %}',
        "base": "{% block title %}default{% end %}",
    }
    env = Environment(loader=DictLoader(files), enable_capture=True, auto_reload=False)
    page = env.get_template("page")

    def unexpected_copy(self, rc):
        pytest.fail("A standalone block can start directly in its defining source")

    monkeypatch.setattr(BlockSource, "context", unexpected_copy)
    with render_context(template_name="outer") as outer, captured_render() as capture:
        result = page.render_block(
            "title", title="<Docs>", owner=lambda: get_render_context().template_name
        )
        assert result == "layout &lt;Docs&gt;"
        assert capture.template_name == "page"
        assert get_render_context() is outer


def test_leaf_setup_failure_keeps_leaf_location_for_parent_fragment():
    files = {
        "page": '{% extends "base" %}\n{% let title = node.titl %}',
        "base": "{% block title %}{{ title }}{% end %}",
    }
    env = Environment(loader=DictLoader(files))
    with pytest.raises(UndefinedError) as caught:
        env.get_template("page").render_block("title", node={"title": "Docs"})
    assert (caught.value.template, caught.value.lineno) == ("page", 2)
