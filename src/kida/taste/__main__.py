"""`python -m kida.taste`: validate, append to, and mine a taste verdict log.

  validate [LOG ...]     check every line of each log (default: the default log)
  append  --rule-id ...  validate one verdict and append it to the log
  candidates [--log P]   print repeated-failure candidate rules as JSON lines (experimental)

Exit codes: 0 ok, 1 invalid verdict or log, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from kida.taste.candidates import propose_candidates
from kida.taste.log import VerdictLogError, append_verdict, default_log_path, iter_verdicts
from kida.taste.verdict import (
    LAYERS,
    LEVELS,
    SEVERITIES,
    VERDICTS,
    TasteVerdict,
    VerdictError,
    now_timestamp,
)

if TYPE_CHECKING:
    from collections.abc import Sequence


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m kida.taste", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    validate = sub.add_parser("validate", help="validate verdict logs")
    validate.add_argument("logs", nargs="*", type=Path)

    append = sub.add_parser("append", help="validate and append one verdict")
    append.add_argument("--log", type=Path)
    append.add_argument("--rule-id", required=True)
    append.add_argument("--skill", help="defaults to the part of --rule-id before the dot")
    append.add_argument("--verdict", required=True, choices=VERDICTS)
    append.add_argument("--severity", choices=SEVERITIES, help="defaults to info for pass")
    append.add_argument("--component", required=True)
    append.add_argument("--route")
    append.add_argument("--screenshot")
    append.add_argument("--rationale", required=True)
    append.add_argument("--level", choices=LEVELS)
    append.add_argument("--layer", choices=LAYERS)
    append.add_argument("--not-applicable", action="store_true")
    append.add_argument("--run-id")
    append.add_argument("--plugin-version")

    candidates = sub.add_parser("candidates", help="propose candidate rules (experimental)")
    candidates.add_argument("--log", type=Path)
    candidates.add_argument("--min-count", type=int, default=3)
    candidates.add_argument("--min-sites", type=int, default=2)
    return parser


def _out(text: str) -> None:
    sys.stdout.write(text)


def _err(text: str) -> None:
    sys.stderr.write(text)


def _validate(logs: Sequence[Path]) -> int:
    status = 0
    for log in logs or [default_log_path()]:
        if not log.exists():
            _err(f"{log}: no such log\n")
            status = 1
            continue
        try:
            count = sum(1 for _ in iter_verdicts(log))
        except VerdictLogError as exc:
            for error in exc.errors:
                _err(f"{exc.path}:{exc.line_number}: {error}\n")
            status = 1
        else:
            _out(f"{log}: {count} valid verdict(s)\n")
    return status


def _append(args: argparse.Namespace) -> int:
    skill = args.skill or args.rule_id.split(".", 1)[0]
    severity = args.severity or ("info" if args.verdict == "pass" else None)
    if severity is None:
        _err("--severity is required for warn and fail verdicts\n")
        return 2
    try:
        verdict = TasteVerdict(
            rule_id=args.rule_id,
            skill=skill,
            severity=severity,
            component=args.component,
            route=args.route,
            screenshot_ref=args.screenshot,
            verdict=args.verdict,
            rationale=args.rationale,
            timestamp=now_timestamp(),
            level=args.level,
            layer=args.layer,
            applicable=not args.not_applicable,
            run_id=args.run_id,
            plugin_version=args.plugin_version,
        )
    except VerdictError as exc:
        for error in exc.errors:
            _err(f"{error}\n")
        return 1
    target = append_verdict(verdict, args.log)
    _out(f"appended to {target}\n")
    return 0


def _candidates(args: argparse.Namespace) -> int:
    try:
        found = propose_candidates(
            iter_verdicts(args.log), min_count=args.min_count, min_sites=args.min_sites
        )
    except VerdictLogError as exc:
        _err(f"{exc}\n")
        return 1
    for candidate in found:
        _out(json.dumps(candidate.to_dict(), ensure_ascii=False) + "\n")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the taste CLI and return its exit code."""
    args = _build_parser().parse_args(argv)
    match args.command:
        case "validate":
            return _validate(args.logs)
        case "append":
            return _append(args)
        case _:
            return _candidates(args)


if __name__ == "__main__":
    raise SystemExit(main())
