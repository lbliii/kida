"""Tests for the taste verdict JSONL log, the candidate stub, and `python -m kida.taste`."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from kida.taste import (
    LOG_ENV_VAR,
    TasteVerdict,
    VerdictLogError,
    append_verdict,
    default_log_path,
    propose_candidates,
    read_verdicts,
)
from kida.taste.__main__ import main

if TYPE_CHECKING:
    from kida.taste.verdict import Severity, VerdictOutcome


def _verdict(
    n: int = 0,
    *,
    rule: str = "color-theory.semantic-color",
    outcome: VerdictOutcome = "fail",
    component: str = "badge",
    route: str | None = "/a",
    severity: Severity | None = None,
) -> TasteVerdict:
    return TasteVerdict(
        rule_id=rule,
        skill=rule.split(".", 1)[0],
        severity=severity or ("info" if outcome == "pass" else "major"),
        component=component,
        route=route,
        screenshot_ref=None,
        verdict=outcome,
        rationale=f"reason {n}",
        timestamp=f"2026-12-10T10:00:{n:02d}Z",
    )


def test_append_creates_log_and_round_trips(tmp_path: Path) -> None:
    log = tmp_path / "deep" / "verdicts.jsonl"
    first, second = _verdict(1), _verdict(2, outcome="pass")
    assert append_verdict(first, log) == log
    append_verdict(second, log)
    assert read_verdicts(log) == [first, second]
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and json.loads(lines[0])["rule_id"] == first.rule_id


def test_missing_log_reads_empty(tmp_path: Path) -> None:
    assert read_verdicts(tmp_path / "nope.jsonl") == []


def test_bad_line_reports_line_number(tmp_path: Path) -> None:
    log = tmp_path / "v.jsonl"
    append_verdict(_verdict(1), log)
    with log.open("a", encoding="utf-8") as handle:
        handle.write('{"schema_version": 1}\n')
    with pytest.raises(VerdictLogError) as info:
        read_verdicts(log)
    assert info.value.line_number == 2


def test_default_log_path_honours_env() -> None:
    assert default_log_path({LOG_ENV_VAR: "/tmp/x.jsonl"}) == Path("/tmp/x.jsonl")
    assert default_log_path({}) == Path(".taste") / "verdicts.jsonl"


def test_concurrent_appends_never_interleave(tmp_path: Path) -> None:
    log = tmp_path / "v.jsonl"

    def work(offset: int) -> None:
        for i in range(25):
            append_verdict(_verdict((offset + i) % 60), log)

    threads = [threading.Thread(target=work, args=(k * 7,)) for k in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(read_verdicts(log)) == 200


def test_candidates_need_repeats_across_sites() -> None:
    verdicts = [
        _verdict(1, component="badge", route="/a"),
        _verdict(2, component="badge", route="/b", outcome="warn", severity="minor"),
        _verdict(3, component="stop", route="/a"),
        _verdict(4, component="stop", route="/a", outcome="pass"),
        _verdict(5, rule="hierarchy.first-glance", component="h", route="/a"),
        _verdict(6, rule="hierarchy.first-glance", component="h", route="/a"),
        _verdict(7, rule="hierarchy.first-glance", component="h", route="/a"),
    ]
    found = propose_candidates(verdicts)
    assert [c.rule_id for c in found] == ["color-theory.semantic-color"]
    candidate = found[0]
    assert (candidate.occurrences, candidate.fail_count, candidate.warn_count) == (3, 2, 1)
    assert candidate.status == "pending-approval"
    assert candidate.max_severity == "major"
    assert candidate.first_seen < candidate.last_seen
    assert propose_candidates(verdicts) == found
    assert propose_candidates(verdicts, min_sites=1)[1].rule_id == "hierarchy.first-glance"


def test_candidates_ignore_not_applicable_and_pass() -> None:
    skipped = [
        TasteVerdict(
            rule_id="signal-mapping.visibility-decision",
            skill="signal-mapping",
            severity="info",
            component=f"c{i}",
            route=None,
            screenshot_ref=None,
            verdict="pass",
            rationale="N/A (no visibility change)",
            timestamp="2026-12-10T10:00:00Z",
            applicable=False,
        )
        for i in range(5)
    ]
    assert propose_candidates(skipped) == []


def test_cli_append_validate_candidates(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "v.jsonl"
    common = ["--log", str(log), "--component", "badge", "--rationale", "r"]
    for route in ("/a", "/b", "/c"):
        code = main(
            [
                "append",
                "--rule-id",
                "color-theory.semantic-color",
                "--verdict",
                "fail",
                "--severity",
                "major",
                "--route",
                route,
                *common,
            ]
        )
        assert code == 0
    assert main(["append", "--rule-id", "hierarchy.x", "--verdict", "pass", *common]) == 0
    capsys.readouterr()

    assert main(["validate", str(log)]) == 0
    assert "4 valid verdict(s)" in capsys.readouterr().out

    assert main(["candidates", "--log", str(log)]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert len(out) == 1 and json.loads(out[0])["occurrences"] == 3


def test_cli_rejects_bad_input(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    log = tmp_path / "v.jsonl"
    args = ["--log", str(log), "--component", "c", "--rationale", "r"]
    assert main(["append", "--rule-id", "hierarchy.x", "--verdict", "fail", *args]) == 2
    assert main(["append", "--rule-id", "nodot", "--verdict", "pass", *args]) == 1
    assert not log.exists()
    log.write_text("not json\n", encoding="utf-8")
    assert main(["validate", str(log)]) == 1
    assert main(["validate", str(tmp_path / "missing.jsonl")]) == 1
    assert "not valid JSON" in capsys.readouterr().err
