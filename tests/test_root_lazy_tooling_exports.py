"""Root exports for coverage, extensions, and render manifests load on first access.

Importing kida must not load those modules, but every name stays in kida.__all__
and resolves to the object its module defines.
"""

from __future__ import annotations

import importlib
import json
import subprocess
import sys

import pytest

import kida

LAZY = {
    "CoverageCollector": "kida.coverage",
    "CoverageResult": "kida.coverage",
    "Extension": "kida.extensions",
    "FreezeCache": "kida.render_manifest",
    "FreezeCacheStats": "kida.render_manifest",
    "ManifestDiff": "kida.render_manifest",
    "RenderManifest": "kida.render_manifest",
    "SearchEntry": "kida.render_manifest",
    "SearchManifestBuilder": "kida.render_manifest",
    "default_field_extractor": "kida.render_manifest",
}


def _run(code: str) -> str:
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    return result.stdout.strip()


def test_import_and_first_render_skip_tooling_modules() -> None:
    out = _run(
        "import sys, json\n"
        "from kida import Environment\n"
        "Environment().from_string('Hi {{ x }}').render(x=1)\n"
        "print(json.dumps([m for m in ('kida.coverage', 'kida.extensions', 'kida.render_manifest') if m in sys.modules]))\n"
    )

    assert json.loads(out) == []


@pytest.mark.parametrize(("name", "module"), sorted(LAZY.items()))
def test_lazy_export_is_the_defining_modules_object(name: str, module: str) -> None:
    owner = importlib.import_module(module)

    assert getattr(kida, name) is getattr(owner, name)
    assert getattr(kida, name) is getattr(kida, name)
    assert name in kida.__all__


@pytest.mark.parametrize("name", sorted(LAZY))
def test_from_import_in_a_fresh_interpreter(name: str) -> None:
    out = _run(f"from kida import {name}\nprint({name}.__module__)\n")

    assert out == LAZY[name]


def test_star_import_and_dir_expose_every_export() -> None:
    out = _run(
        "import json, kida\n"
        "assert set(kida.__all__) <= set(dir(kida))\n"
        "ns = {}\n"
        "exec('from kida import *', ns)\n"
        "print(json.dumps(sorted(set(kida.__all__) - set(ns))))\n"
    )

    assert json.loads(out) == []


def test_unknown_attribute_still_raises() -> None:
    with pytest.raises(AttributeError, match="no attribute 'NotAThing'"):
        _ = kida.NotAThing  # type: ignore[attr-defined]


@pytest.mark.parametrize("name", ["coverage", "extensions", "render_manifest"])
def test_submodules_stay_reachable_as_attributes(name: str) -> None:
    out = _run(f"import kida\nprint(kida.{name}.__name__)\n")

    assert out == f"kida.{name}"
