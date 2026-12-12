"""Pytest configuration and fixtures for Kida tests."""

import os
import re

import pytest

from kida import DictLoader, Environment

# Hypothesis CI profile: more examples when CI=true (slow-tests job, weekly)
if os.environ.get("CI"):
    from hypothesis import settings

    settings.register_profile("ci", max_examples=200, deadline=None)
    settings.load_profile("ci")

# Strip ANSI escape sequences so tests can assert on plain text regardless of TTY
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[a-zA-Z]")


def strip_ansi(text: str) -> str:
    """Remove ANSI escape sequences for plain-text assertions."""
    return _ANSI_RE.sub("", text)


@pytest.fixture
def env():
    """Create a basic Kida Environment."""
    return Environment()


@pytest.fixture
def env_autoescape():
    """Create a Kida Environment with autoescape enabled."""
    return Environment(autoescape=True)


@pytest.fixture
def env_trim():
    """Create a Kida Environment with trim_blocks enabled."""
    return Environment(trim_blocks=True)


@pytest.fixture
def env_with_loader():
    """Create a Kida Environment with DictLoader and test templates."""
    loader = DictLoader(
        {
            "base.html": (
                "<html>"
                "<head>{% block head %}{% endblock %}</head>"
                "<body>{% block body %}{% endblock %}</body>"
                "</html>"
            ),
            "child.html": ('{% extends "base.html" %}{% block body %}Hello World{% endblock %}'),
            "partial.html": "<p>Partial content</p>",
            "macros.html": (
                "{% def greet(name) %}Hello {{ name }}{% end %}"
                "{% def add(a, b) %}{{ a + b }}{% end %}"
            ),
        }
    )
    return Environment(loader=loader)


def assert_template_equal(template_result: str, expected: str) -> None:
    """Assert template result equals expected, normalizing whitespace.

    Args:
        template_result: The actual template rendering result.
        expected: The expected output.

    """
    # Normalize whitespace for comparison
    actual_normalized = " ".join(template_result.split())
    expected_normalized = " ".join(expected.split())
    assert actual_normalized == expected_normalized, (
        f"Template output mismatch:\n"
        f"  Actual: {actual_normalized!r}\n"
        f"  Expected: {expected_normalized!r}"
    )


def assert_contains(template_result: str, *expected_parts: str) -> None:
    """Assert template result contains all expected parts.

    Args:
        template_result: The actual template rendering result.
        expected_parts: Strings that should all be present in the result.

    """
    for part in expected_parts:
        assert part in template_result, (
            f"Template output missing expected content:\n"
            f"  Missing: {part!r}\n"
            f"  Actual: {template_result!r}"
        )


# --- randomized fuzz mode ------------------------------------------------------
# KIDA_FUZZ=random picks one seed per run (or takes KIDA_FUZZ_SEED), applies it to every
# Hypothesis test and prints it, so a failing run can be replayed exactly. See tests/fuzz_budget.py.


def pytest_configure(config):
    from tests import fuzz_budget

    if fuzz_budget.RANDOM and config.getoption("hypothesis_seed", None) is None:
        import random

        config.option.hypothesis_seed = int(
            os.environ.get("KIDA_FUZZ_SEED") or random.SystemRandom().randrange(2**32)
        )


def pytest_report_header(config):
    from tests import fuzz_budget

    if fuzz_budget.RANDOM:
        return f"kida fuzz: random, seed={config.getoption('hypothesis_seed')}, examples={fuzz_budget.RANDOM_EXAMPLES} (replay: KIDA_FUZZ=random KIDA_FUZZ_SEED=<seed>)"
    return "kida fuzz: ci (fixed seed)"
