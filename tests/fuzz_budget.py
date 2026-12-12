"""One place to set how hard the Hypothesis fuzzers try.

    KIDA_FUZZ=ci       (default) fixed seed (derandomize), the per-test example count in the file
    KIDA_FUZZ=random   a fresh seed every run, KIDA_FUZZ_EXAMPLES examples per test (default 1000)

A random run prints its seed in the pytest header; replay it with KIDA_FUZZ_SEED=<n> or
pytest --hypothesis-seed=<n>. The deterministic corpus (seed cases, fixed regressions)
runs unchanged in both modes: only the Hypothesis-generated tests change.
"""

from __future__ import annotations

import os
from typing import Any

from hypothesis import HealthCheck, settings

MODE = os.environ.get("KIDA_FUZZ", "ci")
if MODE not in {"ci", "random"}:
    raise ValueError(f"KIDA_FUZZ must be 'ci' or 'random', got {MODE!r}")
RANDOM = MODE == "random"
RANDOM_EXAMPLES = int(os.environ.get("KIDA_FUZZ_EXAMPLES", "1000"))


def fuzz_settings(max_examples: int = 150, *, weight: int = 1, **kwargs: Any) -> settings:
    """Settings for one fuzz test: fixed and small in CI mode, seeded-random and larger in random mode.

    weight divides the random-mode budget for tests that are slow per example (files, threads).
    """
    kwargs.setdefault("deadline", None)
    kwargs.setdefault("suppress_health_check", [HealthCheck.too_slow, HealthCheck.filter_too_much])
    if RANDOM:
        return settings(
            max_examples=max(RANDOM_EXAMPLES // weight, max_examples), derandomize=False, **kwargs
        )
    return settings(max_examples=max_examples, derandomize=True, **kwargs)
