"""Imported-macro signature probe benchmarks.

Compiled macro functions are recreated on every render, so a per-render
``id(callable)`` cache misses and used to call ``inspect.signature()`` for
every imported macro. This workload imports and calls 20 macros from one
template.

Run with: pytest benchmarks/test_benchmark_imported_macro_signatures.py --benchmark-only -v
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from kida import DictLoader, Environment

if TYPE_CHECKING:
    from pytest_benchmark.fixture import BenchmarkFixture

MACRO_COUNT = 20


def _build_imported_macro_env() -> tuple[Environment, str]:
    defs = "\n".join(
        f"{{% def card_{index}(label) %}}<i>{{{{ label }}}}</i>{{% end %}}"
        for index in range(MACRO_COUNT)
    )
    imports = "".join(
        f"{{% from 'macros.html' import card_{index} %}}" for index in range(MACRO_COUNT)
    )
    calls = "".join(f"{{{{ card_{index}('x') }}}}" for index in range(MACRO_COUNT))
    env = Environment(
        loader=DictLoader(
            {
                "macros.html": defs,
                "page.html": f"{imports}{calls}",
            }
        )
    )
    return env, "page.html"


@pytest.mark.benchmark(group="render:imported-macro-signatures")
def test_imported_macro_signatures(benchmark: BenchmarkFixture) -> None:
    """Render a page that imports and calls 20 macros from one template."""
    env, template_name = _build_imported_macro_env()
    template = env.get_template(template_name)
    expected = "<i>x</i>" * MACRO_COUNT
    assert template.render() == expected
    benchmark(template.render)
