"""Pin the modules a basic import and a tiny first render are allowed to load.

Worker planning, coverage, the extension base, render manifests, analysis, the
CLI, and optional framework or report code stay out of that path. The lists
below are the closure after those deferrals. A new import should update them
on purpose.
"""

from __future__ import annotations

import json
import subprocess
import sys

IMPORT_KIDA = frozenset(
    {
        "kida",
        "kida.__about__",
        "kida.environment",
        "kida.environment.core",
        "kida.environment.filters",
        "kida.environment.filters._collections",
        "kida.environment.filters._debug",
        "kida.environment.filters._html_security",
        "kida.environment.filters._impl",
        "kida.environment.filters._misc",
        "kida.environment.filters._numbers",
        "kida.environment.filters._string",
        "kida.environment.filters._type_conversion",
        "kida.environment.filters._validation",
        "kida.environment.loaders",
        "kida.environment.protocols",
        "kida.environment.registry",
        "kida.environment.tests",
        "kida.exceptions",
        "kida.lexer",
        "kida.observability",
        "kida.render_accumulator",
        "kida.render_capture",
        "kida.render_context",
        "kida.render_stats",
        "kida.sandbox",
        "kida.template",
        "kida.template.cached_blocks",
        "kida.template.core",
        "kida.template.error_enhancement",
        "kida.template.helpers",
        "kida.template.inheritance",
        "kida.template.introspection",
        "kida.template.loop_context",
        "kida.template.render_helpers",
        "kida.tokens",
        "kida.tstring",
        "kida.utils",
        "kida.utils.constants",
        "kida.utils.html",
        "kida.utils.lru_cache",
        "kida.utils.safe_ops",
        "kida.utils.template_keys",
    }
)

# Environment() plus the first source compile of a tiny template.
FIRST_RENDER_EXTRA = frozenset(
    {
        "kida.bytecode_cache",
        "kida.compiler",
        "kida.compiler.analysis_phases",
        "kida.compiler.coalescing",
        "kida.compiler.core",
        "kida.compiler.expressions",
        "kida.compiler.partial_eval",
        "kida.environment.dead_overrides",
        "kida.environment.duplicate_definitions",
        "kida.environment.import_lint",
        "kida.compiler.partial_eval_constants",
        "kida.compiler.partial_eval_dead_code",
        "kida.compiler.partial_eval_expressions",
        "kida.compiler.partial_eval_inlining",
        "kida.compiler.partial_eval_loops",
        "kida.compiler.partial_eval_nodes",
        "kida.compiler.statements",
        "kida.compiler.statements.basic",
        "kida.compiler.statements.caching",
        "kida.compiler.statements.control_flow",
        "kida.compiler.statements.error_handling",
        "kida.compiler.statements.functions",
        "kida.compiler.statements.i18n",
        "kida.compiler.statements.pattern_matching",
        "kida.compiler.statements.special_blocks",
        "kida.compiler.statements.template_structure",
        "kida.compiler.statements.variables",
        "kida.compiler.statements.with_blocks",
        "kida.compiler.utils",
        "kida.environment.globals",
        "kida.nodes",
        "kida.nodes.base",
        "kida.nodes.control_flow",
        "kida.nodes.expressions",
        "kida.nodes.functions",
        "kida.nodes.output",
        "kida.nodes.structure",
        "kida.nodes.variables",
        "kida.parser",
        "kida.parser.blocks",
        "kida.parser.blocks.control_flow",
        "kida.parser.blocks.core",
        "kida.parser.blocks.error_handling",
        "kida.parser.blocks.functions",
        "kida.parser.blocks.i18n",
        "kida.parser.blocks.special_blocks",
        "kida.parser.blocks.template_structure",
        "kida.parser.blocks.variables",
        "kida.parser.core",
        "kida.parser.errors",
        "kida.parser.expressions",
        "kida.parser.statements",
        "kida.parser.tokens",
    }
)

# These serve opt-in tooling. A basic import or a tiny render must not load them.
HEAVY_ABSENT = (
    "kida._cli",
    "kida._cli.bootstrap",
    "kida.analysis",
    "kida.analysis.analyzer",
    "kida.babel",
    "kida.cli",
    "kida.contrib",
    "kida.contrib.django",
    "kida.contrib.flask",
    "kida.contrib.starlette",
    "kida.coverage",
    "kida.diagnostic_collection",
    "kida.diagnostics",
    "kida.dialect",
    "kida.environment.filters._markdown",
    "kida.environment.filters._terminal",
    "kida.environment.markdown",
    "kida.environment.terminal",
    "kida.extensions",
    "kida.formatter",
    "kida.inspection",
    "kida.markdown",
    "kida.readme",
    "kida.render_manifest",
    "kida.taste",
    "kida.terminal",
    "kida.utils.workers",
)


def _run(code: str) -> str:
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def test_import_kida_and_first_render_pin_the_module_set() -> None:
    out = _run(
        "import json, sys\n"
        "import kida\n"
        "imported = sorted(name for name in sys.modules if name == 'kida' or name.startswith('kida.'))\n"
        "from kida import Environment\n"
        "rendered = Environment().from_string('Hello {{ name }}').render(name='World')\n"
        "rendered_modules = sorted(\n"
        "    name for name in sys.modules if name == 'kida' or name.startswith('kida.')\n"
        ")\n"
        "print(json.dumps({'rendered': rendered, 'imported': imported, 'rendered_modules': rendered_modules}))\n"
    )
    payload = json.loads(out)
    imported = set(payload["imported"])
    rendered_modules = set(payload["rendered_modules"])

    assert payload["rendered"] == "Hello World"
    assert imported.isdisjoint(HEAVY_ABSENT)
    assert rendered_modules.isdisjoint(HEAVY_ABSENT)
    assert imported == IMPORT_KIDA
    assert rendered_modules == IMPORT_KIDA | FIRST_RENDER_EXTRA


def test_utils_imports_do_not_load_workers() -> None:
    out = _run(
        "import json, sys\n"
        "from kida.utils.html import html_escape\n"
        "from kida.utils.lru_cache import LRUCache\n"
        "import kida.utils as utils\n"
        "print(json.dumps({\n"
        "    'workers_loaded': 'kida.utils.workers' in sys.modules,\n"
        "    'listed': set(utils.__all__) <= set(dir(utils)),\n"
        "    'escape': html_escape('<'),\n"
        "    'cache': LRUCache.__module__,\n"
        "}))\n"
    )
    payload = json.loads(out)

    assert payload == {
        "workers_loaded": False,
        "listed": True,
        "escape": "&lt;",
        "cache": "kida.utils.lru_cache",
    }


def test_worker_reexports_keep_object_identity() -> None:
    out = _run(
        "import json\n"
        "from kida import WorkerEnvironment, get_optimal_workers, get_profile\n"
        "from kida.utils import (\n"
        "    WorkerEnvironment as utils_alias,\n"
        "    get_optimal_workers as utils_fn,\n"
        "    get_profile as utils_profile,\n"
        ")\n"
        "from kida.utils.workers import Environment, get_optimal_workers as direct\n"
        "from kida.utils.workers import get_profile as direct_profile\n"
        "import kida\n"
        "print(json.dumps({\n"
        "    'alias': WorkerEnvironment is Environment is utils_alias is kida.WorkerEnvironment,\n"
        "    'fn': get_optimal_workers is direct is utils_fn is kida.get_optimal_workers,\n"
        "    'profile': get_profile is direct_profile is utils_profile is kida.get_profile,\n"
        "    'repeat': kida.get_optimal_workers is kida.get_optimal_workers,\n"
        "}))\n"
    )

    assert json.loads(out) == {
        "alias": True,
        "fn": True,
        "profile": True,
        "repeat": True,
    }


def test_utils_star_import_loads_the_same_worker_objects() -> None:
    out = _run(
        "import json, sys\n"
        "import kida.utils as utils\n"
        "assert 'kida.utils.workers' not in sys.modules\n"
        "assert set(utils.__all__) <= set(dir(utils))\n"
        "ns = {}\n"
        "exec('from kida.utils import *', ns)\n"
        "from kida.utils.workers import Environment, get_optimal_workers\n"
        "missing = sorted(set(utils.__all__) - set(ns))\n"
        "print(json.dumps({\n"
        "    'missing': missing,\n"
        "    'alias': ns['WorkerEnvironment'] is Environment,\n"
        "    'fn': ns['get_optimal_workers'] is get_optimal_workers,\n"
        "}))\n"
    )

    assert json.loads(out) == {"missing": [], "alias": True, "fn": True}


def test_utils_workers_attribute_imports_the_submodule() -> None:
    out = _run(
        "import json, sys\n"
        "import kida.utils as utils\n"
        "assert 'kida.utils.workers' not in sys.modules\n"
        "print(json.dumps(utils.workers.__name__))\n"
    )

    assert json.loads(out) == "kida.utils.workers"


def test_utils_unknown_attribute_still_raises() -> None:
    out = _run(
        "import kida.utils as utils\n"
        "try:\n"
        "    utils.not_a_utility\n"
        "except AttributeError as exc:\n"
        "    print(exc)\n"
        "else:\n"
        "    raise SystemExit('missing AttributeError')\n"
    )

    assert out == "module 'kida.utils' has no attribute 'not_a_utility'"
