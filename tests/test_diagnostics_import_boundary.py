"""Guard the diagnostics module against importing the renderer."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import get_type_hints

import pytest

from kida import Environment, SandboxedEnvironment
from kida.diagnostics import DiagnosticReport, diagnose_source

_SOURCE = Path(__file__).resolve().parents[1] / "src" / "kida"


def test_importing_diagnostics_does_not_import_environment() -> None:
    """Importing ``kida.diagnostics`` must not import ``kida.environment``.

    The package initializer is stubbed so this observes ``diagnostics.py``
    itself. ``import kida`` still loads the renderer through ``kida/__init__.py``.
    """
    code = f"""
import json
import sys
import types

pkg = types.ModuleType("kida")
pkg.__path__ = [{str(_SOURCE)!r}]
pkg.__package__ = "kida"
pkg.__file__ = {str(_SOURCE / "__init__.py")!r}
sys.modules["kida"] = pkg

import kida.diagnostics

loaded = sorted(name for name in sys.modules if name == "kida" or name.startswith("kida."))
print(json.dumps(loaded))
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == ["kida", "kida.diagnostics"]


def test_diagnose_source_type_hint_resolves_to_environment() -> None:
    hints = get_type_hints(diagnose_source)

    assert hints["environment"] == Environment | None
    assert hints["return"] is DiagnosticReport


def test_diagnose_source_rejects_a_non_environment() -> None:
    with pytest.raises(TypeError, match=r"environment must be a kida\.Environment"):
        diagnose_source("Hello", environment=object())


def test_diagnose_source_accepts_environment_and_subclass() -> None:
    assert diagnose_source("Hello", environment=Environment()).diagnostics == ()
    assert diagnose_source("Hello", environment=SandboxedEnvironment()).diagnostics == ()
