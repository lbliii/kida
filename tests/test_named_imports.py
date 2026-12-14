"""Named imports export only requested wrappers and preserve the defining scope."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from inspect import Signature
from pathlib import Path
from threading import Event

import pytest

from kida import DictLoader, Environment, ErrorCode, FileSystemLoader
from kida.exceptions import TemplateRuntimeError, UndefinedError
from kida.sandbox import SandboxedEnvironment


class _CallableProbe:
    def __init__(self) -> None:
        self.inspections = 0

    @property
    def __signature__(self) -> Signature:
        self.inspections += 1
        return Signature()

    def __call__(self) -> str:
        return "ok"


def test_named_import_skips_unrequested_callables_and_deduplicates_aliases() -> None:
    env = Environment(loader=DictLoader({"lib": ""}))
    template = env.from_string(
        '{% from "lib" import shown as a, shown as b with context %}{{ a() }}{{ b() }}'
    )
    shown, unused = _CallableProbe(), _CallableProbe()
    assert template.render(shown=shown, unused=unused) == "okok"
    assert unused.inspections == 0
    assert shown.inspections == 1


@pytest.mark.parametrize("environment", [Environment, SandboxedEnvironment])
@pytest.mark.parametrize(
    ("statement", "invoke"),
    [
        ('{% from "lib" import outer as item with context %}', "item"),
        ('{% from "forward" import outer with context %}', "outer"),
        ('{% import "lib" as items with context %}', "items.outer"),
    ],
)
async def test_imported_sibling_and_context_across_render_modes(
    environment: type[Environment], statement: str, invoke: str
) -> None:
    env = environment(
        loader=DictLoader(
            {
                "lib": "{% def inner(x) %}<i>{{ x }}</i>{% end %}"
                "{% def outer(x) %}{{ inner(x) }}{{ suffix }}{% end %}",
                "forward": '{% from "lib" import outer with context %}',
                "page": statement + "{% block body %}{{ " + invoke + "(value) }}{% end %}",
            }
        )
    )
    page = env.get_template("page")
    values = {"value": "<b>", "suffix": "&"}
    expected = "<i>&lt;b&gt;</i>&amp;"
    assert page.render(**values) == expected
    assert page.render_block("body", **values) == expected
    assert "".join(page.render_stream(**values)) == expected
    assert await page.render_async(**values) == expected
    assert "".join([part async for part in page.render_stream_async(**values)]) == expected


def test_named_import_attributes_errors_to_the_correct_template() -> None:
    env = Environment(
        loader=DictLoader(
            {
                "lib": "{% def tag(x) %}{{ x.missing }}{% end %}",
                "bad": '{% from "lib" import tag, absent %}',
                "caller": '{% from "lib" import tag as item %}{{ item(value) }}',
            }
        )
    )
    with pytest.raises(TemplateRuntimeError, match="absent") as error:
        env.get_template("bad").render()
    assert error.value.code is ErrorCode.MACRO_NOT_FOUND
    assert error.value.template_name == "bad"
    with pytest.raises(UndefinedError, match="in lib:1") as undefined:
        env.get_template("caller").render(value={})
    assert "caller:1" in str(undefined.value)


def test_inflight_import_retains_its_siblings_during_invalidation(tmp_path: Path) -> None:
    lib = tmp_path / "lib.html"
    source = (
        "{% def inner() %}old:{{ label }}{% end %}"
        "{% def outer() %}{{ pause() }}{{ inner() }}{% end %}"
    )
    lib.write_text(source)
    env = Environment(loader=FileSystemLoader(tmp_path), auto_reload=False, bytecode_cache=False)
    page = env.from_string('{% from "lib.html" import outer with context %}{{ outer() }}')
    entered, resume = Event(), Event()

    def pause() -> str:
        entered.set()
        assert resume.wait(10)
        return ""

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(page.render, pause=pause, label="<A>")
        try:
            assert entered.wait(10)
            lib.write_text(source.replace("old:", "new:"))
            env.clear_template_cache(["lib.html"])
            assert page.render(pause=lambda: "", label="<B>") == "new:&lt;B&gt;"
        finally:
            resume.set()
        assert first.result() == "old:&lt;A&gt;"
