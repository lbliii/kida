"""In-repo advice seam between multi-root inspection and analysis.

``kida.inspection.advise_encapsulation_roots`` is the supported entry point.
These names are the contract that orchestrator calls. They are not part of
``kida.analysis.__all__`` and are not exported from ``kida``.
"""

from __future__ import annotations

from kida.analysis.advice_context import (
    _context_key as context_key,
)
from kida.analysis.advice_context import (
    _enrich_diagnostic as enrich_diagnostic,
)
from kida.analysis.advice_context import (
    _transparent_spans as transparent_spans,
)
from kida.analysis.encapsulation_advice import (
    _advise_flattening as advise_flattening,
)
from kida.analysis.encapsulation_advice import (
    _OwnedTemplate as OwnedTemplate,
)
from kida.analysis.extraction_advice import (
    _advise_extraction_source as advise_open_extraction,
)
from kida.analysis.extraction_advice import (
    _parse as parse_profiled_source,
)

__all__ = [
    "OwnedTemplate",
    "advise_flattening",
    "advise_open_extraction",
    "context_key",
    "enrich_diagnostic",
    "parse_profiled_source",
    "transparent_spans",
]
