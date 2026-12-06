"""The in-repo collection and advice seams stay aliases of the implementations."""

from __future__ import annotations

import json
import subprocess
import sys

from kida.analysis import advice
from kida.analysis.advice_context import _context_key, _enrich_diagnostic, _transparent_spans
from kida.analysis.encapsulation_advice import _advise_flattening, _OwnedTemplate
from kida.analysis.extraction_advice import _advise_extraction_source, _parse
from kida.diagnostic_collection import __all__ as collection_exports


def test_collection_contract_names_are_explicit() -> None:
    assert collection_exports == [
        "CheckResult",
        "collect_check_diagnostics",
        "collect_inventory_diagnostics",
        "collect_source_diagnostics",
        "exception_diagnostic",
        "exception_template_path",
        "loader_ownership_diagnostic",
        "with_inventory_metadata",
    ]


def test_advice_contract_aliases_the_owning_helpers() -> None:
    assert advice.context_key is _context_key
    assert advice.enrich_diagnostic is _enrich_diagnostic
    assert advice.transparent_spans is _transparent_spans
    assert advice.OwnedTemplate is _OwnedTemplate
    assert advice.advise_flattening is _advise_flattening
    assert advice.advise_open_extraction is _advise_extraction_source
    assert advice.parse_profiled_source is _parse


def test_importing_diagnostics_does_not_load_collection() -> None:
    code = """
import json
import sys
import kida.diagnostics
tracked = ["kida.diagnostic_collection", "kida.analysis.advice"]
print(json.dumps([name for name in tracked if name in sys.modules]))
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
    )
    assert json.loads(result.stdout) == []
