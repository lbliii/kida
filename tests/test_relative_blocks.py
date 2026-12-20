"""Relative paths in inherited block bodies and their setup."""

import pytest

from kida import DictLoader, Environment
from kida.exceptions import TemplateNotFoundError


@pytest.mark.parametrize("owner", ["pages", "layouts"])
@pytest.mark.parametrize("reload", [True, False])
async def test_inherited_relative_paths_use_defining_template(owner, reload):
    block = (
        '{% block body %}{% from "./tools" import label %}{{ label() }}'
        '{% include "./card" %}{% end %}'
    )
    files = {
        "layouts/base": "[" + (block if owner == "layouts" else "{% block body %}{% end %}") + "]",
        "pages/page": '{% extends "../layouts/base" %}' + (block if owner == "pages" else ""),
    }
    for directory in ("layouts", "pages"):
        files[f"{directory}/tools"] = "{% def label() %}" + directory + "{% end %}"
        files[f"{directory}/card"] = directory + ":{{ title }}"
    env = Environment(loader=DictLoader(files), auto_reload=reload)
    page = env.get_template("pages/page")
    ctx = {"title": "<doc>"}
    expected = f"{owner}{owner}:&lt;doc&gt;"
    assert page.render(ctx) == f"[{expected}]"
    assert page.render_block("body", ctx) == expected
    assert "".join(page.render_stream(ctx)) == f"[{expected}]"
    assert "".join([s async for s in page.render_stream_async(ctx)]) == f"[{expected}]"
    assert "".join([s async for s in page.render_block_stream_async("body", ctx)]) == expected


def test_inherited_relative_setup_import_and_missing_include():
    files = {
        "layouts/base": '{% from "./tools" import label %}{% block body %}{{ label() }}{% end %}',
        "layouts/tools": "{% def label() %}right{% end %}",
        "pages/tools": "{% def label() %}wrong{% end %}",
        "pages/page": '{% extends "layouts/base" %}',
        "pages/broken": '{% extends "layouts/base" %}{% block body %}{% include "./missing" %}{% end %}',
        "layouts/missing": "wrong",
    }
    env = Environment(loader=DictLoader(files))
    page = env.get_template("pages/page")
    assert page.render() == page.render_block("body") == "right"
    with pytest.raises(TemplateNotFoundError, match="pages/broken"):
        env.get_template("pages/broken").render()
