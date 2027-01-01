"""Repeated macro-import benchmarks.

Measures a page that imports many macro files repeatedly, the pattern that
re-executed imported templates and re-wrapped namespaces on every ``{% from %}``.

Run with: pytest benchmarks/test_benchmark_macro_imports.py --benchmark-only -v
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest

from kida import DictLoader, Environment

if TYPE_CHECKING:
    from pytest_benchmark.fixture import BenchmarkFixture

MACRO_FILES = 12
IMPORT_ROUNDS = 8


def _build_import_env() -> tuple[Environment, str]:
    templates: dict[str, str] = {}
    imports: list[str] = []
    calls: list[str] = []
    for index in range(MACRO_FILES):
        name = f"macros/m{index}.html"
        templates[name] = f"{{% def card_{index}(label) %}}<i>{{{{ label }}}}</i>{{% end %}}"
        imports.append(f"{{% from '{name}' import card_{index} %}}")
        calls.append(f"{{{{ card_{index}('x') }}}}")
    body = "\n".join(imports) + "\n" + "".join(calls)
    templates["page.html"] = "\n".join(body for _ in range(IMPORT_ROUNDS))
    env = Environment(loader=DictLoader(templates), auto_reload=True)
    return env, "page.html"


@pytest.mark.benchmark(group="render:macro-imports")
def test_repeated_macro_imports(benchmark: BenchmarkFixture) -> None:
    """Render a template that re-imports many macro files."""
    env, template_name = _build_import_env()
    template = env.get_template(template_name)
    result = template.render()
    assert result.count("<i>x</i>") == MACRO_FILES * IMPORT_ROUNDS
    benchmark(template.render)
