"""Regression tests for the arithmetic size guard (K-RUN-018).

A template like `{{ 9 ** 9 ** 9 }}` used to make Python build a ~50 GB integer and take the
machine down. Every hostile case here runs in a child process under a polling
memory watchdog (see `memory_watchdog.py`), so a regression kills the child instead of
the test machine, and each case must fail fast with a clear `SizeLimitError`.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import pytest

from kida import Environment
from kida.exceptions import ErrorCode, SizeLimitError
from kida.sandbox import SandboxedEnvironment
from tests.memory_watchdog import GuardedRun, run_python_guarded

RSS_LIMIT_MB = 2048
FAST_SECONDS = 1.0

INT_BITS = "max_int_bits"
SEQ_SIZE = "max_sequence_size"


@dataclass(frozen=True)
class Hostile:
    """One template that must be refused before it builds its result."""

    id: str
    source: str
    setting: str
    # A dict, or Python source for one when a value is too big for JSON (>4300 digits).
    context: dict[str, Any] | str = field(default_factory=dict)
    static: dict[str, Any] | None = None
    # The sandbox's own range() limit (SecurityError, K-SEC-003) fires first for ranges.
    sandbox_range: bool = False


HOSTILE: tuple[Hostile, ...] = (
    # ** with literals, nested and chained
    Hostile("pow-literal-tower", "{{ 9**9**9 }}", INT_BITS),
    Hostile("pow-literal-parens", "{{ (2**64)**(2**64) }}", INT_BITS),
    Hostile("pow-literal-big-exponent", "{{ 2 ** 100000000 }}", INT_BITS),
    Hostile("pow-negative-base", "{{ (-7) ** 10**9 }}", INT_BITS),
    Hostile("pow-in-if-condition", "{% if 9**9**9 %}yes{% end %}", INT_BITS),
    Hostile("pow-in-set", "{% set n = 9**9**9 %}{{ n }}", INT_BITS),
    # ** with values from the render context
    Hostile("pow-ctx", "{{ base ** exp }}", INT_BITS, {"base": 9, "exp": 9**9}),
    Hostile("pow-ctx-tower", "{{ x ** x ** x }}", INT_BITS, {"x": 9}),
    Hostile("pow-ctx-nested", "{{ (b ** e) ** (b ** e) }}", INT_BITS, {"b": 2, "e": 64}),
    Hostile(
        "pow-ctx-giant-operands",
        "{{ base ** exp }}",
        INT_BITS,
        {"base": 2**64, "exp": 2**64},
    ),
    Hostile(
        "pow-static-context",
        "{{ base ** exp }}",
        INT_BITS,
        {"base": 9, "exp": 9**9},
        static={"base": 9, "exp": 9**9},
    ),
    # repeated multiplication of integers
    Hostile("mul-ctx-chain", "{{ x * x * x * x }}", INT_BITS, "{'x': 10**300000}"),
    Hostile("mul-literal-products", "{{ 10**300000 * 10**300000 }}", INT_BITS),
    Hostile(
        "mul-loop-squaring",
        "{% let n = 3 %}{% for i in range(40) %}{% let n = n * n %}{% end %}{{ n }}",
        INT_BITS,
    ),
    # string and list repetition
    Hostile("rep-str-literal", "{{ 'a' * 10**12 }}", SEQ_SIZE),
    Hostile("rep-str-literal-reversed", "{{ 10**12 * 'a' }}", SEQ_SIZE),
    Hostile("rep-str-overflow", "{{ 'ab' * 10**30 }}", SEQ_SIZE),
    Hostile("rep-str-ctx", "{{ s * n }}", SEQ_SIZE, {"s": "abc", "n": 10**12}),
    Hostile("rep-str-ctx-reversed", "{{ n * s }}", SEQ_SIZE, {"s": "abc", "n": 10**12}),
    Hostile("rep-list-literal", "{{ ([0] * 10**12) | length }}", SEQ_SIZE),
    Hostile(
        "rep-list-ctx", "{{ (items * n) | length }}", SEQ_SIZE, {"items": [1, 2, 3], "n": 10**12}
    ),
    Hostile("rep-nested", "{{ (('a' * 10**6) * 10**6) | length }}", SEQ_SIZE),
    Hostile(
        "rep-doubling-loop",
        '{% let s = "ab" %}{% for i in range(60) %}{% let s = s * 2 %}{% end %}{{ s | length }}',
        SEQ_SIZE,
    ),
    # growth by concatenation
    Hostile(
        "concat-tilde-doubling",
        '{% let s = "ab" %}{% for i in range(60) %}{% let s = s ~ s %}{% end %}{{ s | length }}',
        SEQ_SIZE,
    ),
    Hostile(
        "concat-plus-doubling",
        '{% let s = "ab" %}{% for i in range(60) %}{% let s = s + s %}{% end %}{{ s | length }}',
        SEQ_SIZE,
    ),
    Hostile(
        "concat-list-doubling",
        "{% let l = [1, 2] %}{% for i in range(60) %}{% let l = l + l %}{% end %}{{ l | length }}",
        SEQ_SIZE,
    ),
    # range-like helpers
    Hostile("range-global", "{{ range(10**12) | list | length }}", SEQ_SIZE, sandbox_range=True),
    Hostile("range-literal", "{{ (1..10**12) | list | length }}", SEQ_SIZE, sandbox_range=True),
    Hostile(
        "range-ctx", "{{ range(n) | list | length }}", SEQ_SIZE, {"n": 10**12}, sandbox_range=True
    ),
    Hostile("range-past-maxsize", "{{ range(10**30) | length }}", SEQ_SIZE, sandbox_range=True),
    Hostile(
        "range-step", "{{ range(0, 10**12, 2) | list | length }}", SEQ_SIZE, sandbox_range=True
    ),
    Hostile(
        "range-in-for",
        "{% for i in range(10**12) %}{% break %}{% end %}x",
        SEQ_SIZE,
        sandbox_range=True,
    ),
    # filters that allocate by an argument
    Hostile("filter-center", '{{ "a" | center(10**12) }}', SEQ_SIZE),
    Hostile("filter-center-ctx", "{{ s | center(w) }}", SEQ_SIZE, {"s": "a", "w": 10**12}),
    Hostile("filter-indent", '{{ "a\\nb" | indent(10**12) }}', SEQ_SIZE),
    Hostile("filter-batch-fill", "{{ [1] | batch(10**12, 0) | length }}", SEQ_SIZE),
    Hostile("filter-slice", "{{ [1, 2] | slice(10**12) | length }}", SEQ_SIZE),
)


_CHILD = r"""
import json, sys, time
from kida import Environment, SandboxedEnvironment

kind = sys.argv[1]
cls = {"default": Environment, "sandbox": SandboxedEnvironment}[kind]
for case in json.loads(sys.argv[2]):
    row = {"id": case["id"]}
    env = cls()
    started = time.perf_counter()
    try:
        kwargs = {"static_context": case["static"]} if case.get("static") else {}
        template = env.from_string(case["source"], name="guard.html", **kwargs)
        row["compile_s"] = time.perf_counter() - started
        started = time.perf_counter()
        context = case["context"]
        if isinstance(context, str):
            context = eval(context)
        row["output"] = template.render(**context)[:80]
        row["status"] = "rendered"
    except BaseException as exc:
        row["status"] = "error"
        row["type"] = type(exc).__name__
        code = getattr(exc, "code", None)
        row["code"] = getattr(code, "value", code)
        for name in ("setting", "limit", "template_name", "lineno"):
            row[name] = getattr(exc, name, None)
        row["message"] = str(exc)[:600]
    row["render_s"] = time.perf_counter() - started
    print(json.dumps(row), flush=True)
"""


def _run_batch(kind: str) -> tuple[GuardedRun, dict[str, dict[str, Any]]]:
    payload = [
        {"id": c.id, "source": c.source, "context": c.context, "static": c.static} for c in HOSTILE
    ]
    run = run_python_guarded(
        _CHILD, kind, json.dumps(payload), rss_limit_mb=RSS_LIMIT_MB, wall_seconds=120
    )
    rows = {}
    for line in run.stdout.splitlines():
        row = json.loads(line)
        rows[row["id"]] = row
    return run, rows


@pytest.fixture(scope="module", params=["default", "sandbox"])
def batch(request: pytest.FixtureRequest) -> tuple[str, GuardedRun, dict[str, dict[str, Any]]]:
    """Render every hostile template once per environment kind, under the watchdog."""
    run, rows = _run_batch(request.param)
    return request.param, run, rows


@pytest.mark.parametrize("case", HOSTILE, ids=lambda c: c.id)
def test_hostile_template_fails_fast_with_a_clear_error(
    batch: tuple[str, GuardedRun, dict[str, dict[str, Any]]], case: Hostile
) -> None:
    kind, run, rows = batch
    assert run.killed_for is None, (
        f"watchdog killed the {kind} run ({run.killed_for}, peak {run.peak_rss_mb:.0f} MB) "
        f"after {sorted(rows)[-1:]}; stderr: {run.stderr[-300:]}"
    )
    row = rows.get(case.id)
    assert row is not None, f"no result for {case.id}; child stderr: {run.stderr[-300:]}"
    assert row["status"] == "error", f"{case.id} rendered {row.get('output')!r} in {kind}"
    assert row["render_s"] < FAST_SECONDS
    assert row.get("compile_s", 0) < FAST_SECONDS  # compiling never folds the huge value

    if kind == "sandbox" and case.sandbox_range:
        assert row["type"] == "SecurityError"
        assert row["code"] == ErrorCode.RANGE_LIMIT.value
        return
    assert row["type"] == "SizeLimitError", row["message"]
    assert row["code"] == ErrorCode.SIZE_LIMIT.value
    assert row["setting"] == case.setting
    assert row["limit"] > 0
    # The error names the limit and points at the template.
    assert case.setting in row["message"]
    assert f"{row['limit']:,}" in row["message"]
    assert row["template_name"] == "guard.html"
    assert row["lineno"] == 1


def test_watchdog_reports_a_runaway_child_instead_of_hanging() -> None:
    run = run_python_guarded(
        "x = bytearray(1024 * 1024 * 1024)\nimport time\nwhile True:\n    time.sleep(1)\n",
        rss_limit_mb=300,
        wall_seconds=30,
    )
    assert run.killed_for == "memory"


def test_lshift_is_not_template_syntax() -> None:
    # Kida has no << operator. If one is added it must go through the guard.
    env = Environment()
    try:
        template = env.from_string("{{ 1 << n }}")
    except Exception:
        return
    with pytest.raises(SizeLimitError):
        template.render(n=10**12)


# --- defaults, configuration, and the error itself --------------------------------


def test_defaults_are_on_in_both_environments_and_tighter_in_the_sandbox() -> None:
    plain = Environment()
    sandbox = SandboxedEnvironment()
    assert plain.max_int_bits == 1_000_000
    assert plain.max_sequence_size == 10_000_000
    assert sandbox.max_int_bits == 100_000
    assert sandbox.max_sequence_size == 1_000_000


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "10"])
@pytest.mark.parametrize("name", [INT_BITS, SEQ_SIZE])
def test_invalid_limits_are_rejected(name: str, bad: object) -> None:
    with pytest.raises(ValueError, match=name):
        Environment(**{name: bad})


def test_limits_are_configurable_and_boundaries_are_exact() -> None:
    env = Environment(max_int_bits=64, max_sequence_size=10)
    assert env.from_string("{{ 2 ** 63 }}").render() == str(2**63)
    assert env.from_string("{{ x * y }}").render(x=2**32, y=2**31) == str(2**63)
    with pytest.raises(SizeLimitError) as pow_error:
        env.from_string("{{ 2 ** 64 }}").render()
    assert pow_error.value.limit == 64
    with pytest.raises(SizeLimitError):
        env.from_string("{{ x * y }}").render(x=2**32, y=2**32)
    assert env.from_string("{{ 'a' * 10 }}").render() == "a" * 10
    with pytest.raises(SizeLimitError):
        env.from_string("{{ 'a' * 11 }}").render()
    assert env.from_string("{{ range(10) | list | length }}").render() == "10"
    with pytest.raises(SizeLimitError):
        env.from_string("{{ range(11) | list | length }}").render()


def test_limits_can_be_turned_off_with_none() -> None:
    env = Environment(max_int_bits=None, max_sequence_size=None)
    assert env.from_string("{{ (2 ** 2000000) > 1 }}").render() == "True"
    assert env.from_string("{{ ('a' * 20000000) | length }}").render() == "20000000"


def test_sandbox_limits_are_configurable_too() -> None:
    env = SandboxedEnvironment(max_int_bits=2_000_000)
    assert env.from_string("{{ (2 ** 1500000) > 1 }}").render() == "True"


def test_error_is_a_template_runtime_error_with_location_and_snippet() -> None:
    from kida.exceptions import TemplateRuntimeError

    source = "line one\nline two\n{{ 9 ** 9 ** 9 }}\n"
    with pytest.raises(SizeLimitError) as raised:
        Environment().from_string(source, name="page.html").render()
    error = raised.value
    assert isinstance(error, TemplateRuntimeError)
    assert (error.template_name, error.lineno) == ("page.html", 3)
    assert (error.setting, error.limit) == (INT_BITS, 1_000_000)
    text = str(error)
    assert "page.html:3" in text
    assert "9 ** 9 ** 9" in text
    assert error.code is ErrorCode.SIZE_LIMIT
    assert "K-RUN-018" in error.format_compact()
    assert error.suggestion is not None
    assert INT_BITS in error.suggestion


def test_error_location_survives_include() -> None:
    from kida import DictLoader

    env = Environment(
        loader=DictLoader(
            {"outer.html": "a\n{% include 'inner.html' %}", "inner.html": "\n{{ 2 ** n }}"}
        )
    )
    with pytest.raises(SizeLimitError) as raised:
        env.get_template("outer.html").render(n=10**9)
    assert raised.value.template_name == "inner.html"
    assert raised.value.lineno == 2


def test_compiling_huge_constants_does_not_hang_or_raise() -> None:
    env = Environment()
    for source in ("{{ 9**9**9 }}", "{% if 2 ** 10**9 %}x{% end %}", "{{ 'a' * 10**12 }}"):
        env.from_string(source)  # fold declines; only rendering raises


def test_dead_branches_with_huge_values_still_render() -> None:
    env = Environment()
    assert env.from_string("{% if false %}{{ 9**9**9 }}{% end %}ok").render() == "ok"
    assert env.from_string("{% if n > 5 %}{{ 9**9**9 }}{% end %}ok").render(n=1) == "ok"


def test_changing_a_limit_after_creation_needs_clear_cache() -> None:
    env = Environment()
    assert env.from_string("{{ 2 ** 70 }}").render() == str(2**70)
    env.max_int_bits = 64
    env.clear_cache()
    with pytest.raises(SizeLimitError):
        env.from_string("{{ 2 ** 70 }}").render()


# --- normal arithmetic keeps working -----------------------------------------------

BIG = 10**10000  # 33k bits: large, but inside every default limit


@pytest.mark.parametrize("env_cls", [Environment, SandboxedEnvironment], ids=["default", "sandbox"])
@pytest.mark.parametrize(
    ("source", "context", "expected"),
    [
        ("{{ 2 ** 100 }}", {}, str(2**100)),
        (
            "{{ 12345678901234567890 * 98765432109876543210 }}",
            {},
            str(12345678901234567890 * 98765432109876543210),
        ),
        ("{{ (2 ** 60000) % 1000003 }}", {}, str(pow(2, 60000, 1000003))),
        ("{{ (x * x) % 1000007 }}", {"x": BIG}, str(BIG * BIG % 1000007)),
        ("{{ (x ** 2) % 1000007 }}", {"x": BIG}, str(BIG**2 % 1000007)),
        ("{{ 2.5 ** 2 }}", {}, "6.25"),
        ("{{ 2 ** -2 }}", {}, "0.25"),
        ("{{ 3 * 2.5 }}", {}, "7.5"),
        ("{{ 2.0 ** 100 }}", {}, str(2.0**100)),
        ("{{ 1 ** 10**12 }}", {}, "1"),
        ("{{ (-1) ** 10**12 }}", {}, "1"),
        ("{{ 0 ** 10**12 }}", {}, "0"),
        ("{{ 5 * true }}", {}, "5"),
        ("{{ ('ab' * 1000) | length }}", {}, "2000"),
        ("{{ s * 3 }}", {"s": "xy"}, "xyxyxy"),
        ("{{ 3 * s }}", {"s": "xy"}, "xyxyxy"),
        ("{{ ([0] * 100000) | length }}", {}, "100000"),
        ("{{ (items * 2) | length }}", {"items": [1, 2, 3]}, "6"),
        ("{{ 'ab' * 0 }}|{{ 'ab' * -3 }}|", {}, "||"),
        ("{{ range(5000) | list | length }}", {}, "5000"),
        ("{{ (1..100) | list | length }}", {}, "100"),
        ("{{ 'ab' | center(10) }}", {}, "    ab    "),
        ("{{ 'a\\nb' | indent(2) }}", {}, "a\n  b"),
        ("{{ [1, 2, 3] | batch(2, 0) | length }}", {}, "2"),
        ("{{ [1, 2, 3] | slice(2) | length }}", {}, "2"),
        ("{{ 'ab' ~ 'cd' }}{{ 'ab' + 'cd' }}{{ [1] + [2] }}", {}, "abcdabcd[1, 2]"),
        (
            "{% let f = 1 %}{% for i in range(1, 300) %}{% let f = f * i %}{% end %}{{ f % 1000003 }}",
            {},
            str(__import__("math").factorial(299) % 1000003),
        ),
    ],
)
def test_normal_arithmetic_still_works(
    env_cls: type[Environment], source: str, context: dict[str, Any], expected: str
) -> None:
    assert env_cls().from_string(source).render(**context) == expected
