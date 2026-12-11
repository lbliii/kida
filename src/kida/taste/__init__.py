"""Taste engine: the frozen verdict format that design-perception emits, and its local log.

Zero dependencies. Import from here; the submodules are implementation detail.
See `docs/taste/verdict-format.md` for the spec.
"""

from __future__ import annotations

from kida.taste.candidates import CandidateRule, propose_candidates
from kida.taste.log import (
    DEFAULT_LOG_PATH,
    LOG_ENV_VAR,
    VerdictLogError,
    append_verdict,
    default_log_path,
    iter_verdicts,
    read_verdicts,
)
from kida.taste.verdict import (
    LAYERS,
    LEVELS,
    SCHEMA_VERSION,
    SEVERITIES,
    VERDICTS,
    TasteVerdict,
    VerdictError,
    now_timestamp,
    validate_verdict,
)

__all__ = [
    "DEFAULT_LOG_PATH",
    "LAYERS",
    "LEVELS",
    "LOG_ENV_VAR",
    "SCHEMA_VERSION",
    "SEVERITIES",
    "VERDICTS",
    "CandidateRule",
    "TasteVerdict",
    "VerdictError",
    "VerdictLogError",
    "append_verdict",
    "default_log_path",
    "iter_verdicts",
    "now_timestamp",
    "propose_candidates",
    "read_verdicts",
    "validate_verdict",
]
