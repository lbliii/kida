"""EXPERIMENTAL stub: turn repeated non-pass verdicts into candidate rules.

A candidate is only a proposal. Its status is always `pending-approval`; nothing
here approves, writes, or applies a rule. Approval storage, Kida component
defaults and lint checks are planned in `docs/taste/PLAN.md` and are not part
of the frozen v1 verdict format. The candidate shape may change without a version bump.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

if TYPE_CHECKING:
    from collections.abc import Iterable

    from kida.taste.verdict import TasteVerdict

__all__ = ["CandidateRule", "propose_candidates"]

_SEVERITY_ORDER: Final = {"info": 0, "minor": 1, "major": 2, "blocker": 3}
_MAX_SAMPLES: Final = 3


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidateRule:
    """A rule that keeps failing or warning in the same way and may deserve a default or lint."""

    candidate_id: str
    rule_id: str
    skill: str
    status: str
    occurrences: int
    fail_count: int
    warn_count: int
    max_severity: str
    sites: tuple[tuple[str, str | None], ...]
    first_seen: str
    last_seen: str
    sample_rationales: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        """Return the candidate as a JSON-ready dict."""
        return {
            "candidate_id": self.candidate_id,
            "rule_id": self.rule_id,
            "skill": self.skill,
            "status": self.status,
            "occurrences": self.occurrences,
            "fail_count": self.fail_count,
            "warn_count": self.warn_count,
            "max_severity": self.max_severity,
            "sites": [list(site) for site in self.sites],
            "first_seen": self.first_seen,
            "last_seen": self.last_seen,
            "sample_rationales": list(self.sample_rationales),
        }


def propose_candidates(
    verdicts: Iterable[TasteVerdict], *, min_count: int = 3, min_sites: int = 2
) -> list[CandidateRule]:
    """Group applicable warn and fail verdicts by rule and propose the repeated ones.

    A rule becomes a candidate when it has at least *min_count* non-pass verdicts
    across at least *min_sites* distinct (component, route) sites. Results are
    sorted most-repeated first, then by rule id, so output is deterministic.
    """
    groups: dict[str, list[TasteVerdict]] = {}
    for verdict in verdicts:
        if verdict.verdict != "pass" and verdict.applicable:
            groups.setdefault(verdict.rule_id, []).append(verdict)

    found: list[CandidateRule] = []
    for rule_id, items in groups.items():
        sites = {(item.component, item.route) for item in items}
        if len(items) < min_count or len(sites) < min_sites:
            continue
        ordered = sorted(items, key=lambda item: item.timestamp)
        samples: list[str] = []
        for item in ordered:
            if item.rationale not in samples:
                samples.append(item.rationale)
            if len(samples) == _MAX_SAMPLES:
                break
        found.append(
            CandidateRule(
                candidate_id="cand-" + hashlib.sha256(rule_id.encode()).hexdigest()[:12],
                rule_id=rule_id,
                skill=items[0].skill,
                status="pending-approval",
                occurrences=len(items),
                fail_count=sum(1 for item in items if item.verdict == "fail"),
                warn_count=sum(1 for item in items if item.verdict == "warn"),
                max_severity=max(
                    (item.severity for item in items), key=_SEVERITY_ORDER.__getitem__
                ),
                sites=tuple(sorted(sites, key=lambda site: (site[0], site[1] or ""))),
                first_seen=ordered[0].timestamp,
                last_seen=ordered[-1].timestamp,
                sample_rationales=tuple(samples),
            )
        )
    found.sort(key=lambda candidate: (-candidate.occurrences, candidate.rule_id))
    return found
