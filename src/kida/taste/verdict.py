"""Frozen v1 taste-verdict format emitted by the design-perception plugin.

A verdict is one rule's answer for one component on one route. The JSON shape is
defined by `schemas/taste/v1/verdict.schema.json`; this module is its zero-dependency
Python mirror (a frozen dataclass plus a validator) and adds the one rule JSON
Schema cannot express: the part of `rule_id` before the dot must equal `skill`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final, Literal, Self

__all__ = [
    "LAYERS",
    "LEVELS",
    "SCHEMA_VERSION",
    "SEVERITIES",
    "VERDICTS",
    "TasteVerdict",
    "VerdictError",
    "now_timestamp",
    "validate_verdict",
]

SCHEMA_VERSION: Final = 1

VerdictOutcome = Literal["pass", "warn", "fail"]
Severity = Literal["info", "minor", "major", "blocker"]
Level = Literal["primitive", "component", "layout", "view"]
Layer = Literal["structure", "experience", "signal"]

VERDICTS: Final[tuple[str, ...]] = ("pass", "warn", "fail")
SEVERITIES: Final[tuple[str, ...]] = ("info", "minor", "major", "blocker")
LEVELS: Final[tuple[str, ...]] = ("primitive", "component", "layout", "view")
LAYERS: Final[tuple[str, ...]] = ("structure", "experience", "signal")

_REQUIRED: Final[tuple[str, ...]] = (
    "schema_version",
    "rule_id",
    "skill",
    "severity",
    "component",
    "route",
    "screenshot_ref",
    "verdict",
    "rationale",
    "timestamp",
)
_OPTIONAL: Final[tuple[str, ...]] = ("level", "layer", "applicable", "run_id", "plugin_version")
_KEBAB: Final = r"[a-z][a-z0-9]*(?:-[a-z0-9]+)*"


class VerdictError(ValueError):
    """A verdict (or verdict log line) does not match the v1 format."""

    def __init__(self, errors: list[str]) -> None:
        self.errors: tuple[str, ...] = tuple(errors)
        super().__init__("; ".join(errors))


def now_timestamp() -> str:
    """Return the current UTC time in the format the schema requires."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def _is_kebab_pair(value: str) -> bool:
    return re.fullmatch(rf"{_KEBAB}\.{_KEBAB}", value) is not None


def _is_timestamp(value: str) -> bool:
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z", value) is None:
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def _check_string(
    errors: list[str],
    data: Mapping[str, Any],
    key: str,
    *,
    min_length: int = 0,
    max_length: int,
    nullable: bool = False,
) -> str | None:
    value = data[key]
    if value is None and nullable:
        return None
    if not isinstance(value, str):
        errors.append(f"{key}: expected {'string or null' if nullable else 'string'}")
        return None
    if len(value) < min_length:
        errors.append(f"{key}: must not be empty")
    if len(value) > max_length:
        errors.append(f"{key}: longer than {max_length} characters")
    return value


def validate_verdict(raw: object) -> list[str]:
    """Return every problem with *data* as a list of messages; empty means valid."""
    if not isinstance(raw, Mapping):
        return ["verdict must be a JSON object"]
    data: Mapping[str, Any] = {str(key): value for key, value in raw.items()}
    errors: list[str] = []
    errors.extend(f"{key}: required" for key in _REQUIRED if key not in data)
    errors.extend(
        f"{key}: unknown field (v1 allows no extra fields)"
        for key in data
        if key not in _REQUIRED and key not in _OPTIONAL
    )
    if errors and any(key not in data for key in _REQUIRED):
        return errors

    version = data["schema_version"]
    if isinstance(version, bool) or version != SCHEMA_VERSION or not isinstance(version, int):
        errors.append(f"schema_version: must be the integer {SCHEMA_VERSION}")

    rule_id = _check_string(errors, data, "rule_id", max_length=100)
    skill = _check_string(errors, data, "skill", max_length=60)
    if rule_id is not None and not _is_kebab_pair(rule_id):
        errors.append("rule_id: must look like '<skill>.<check>' in kebab-case")
    if skill is not None and re.fullmatch(_KEBAB, skill) is None:
        errors.append("skill: must be kebab-case")
    if (
        rule_id is not None
        and skill is not None
        and _is_kebab_pair(rule_id)
        and rule_id.split(".", 1)[0] != skill
    ):
        errors.append("rule_id: the part before the dot must equal skill")

    _check_string(errors, data, "component", min_length=1, max_length=200)
    _check_string(errors, data, "route", max_length=500, nullable=True)
    _check_string(errors, data, "screenshot_ref", max_length=1000, nullable=True)
    _check_string(errors, data, "rationale", min_length=1, max_length=2000)

    stamp = _check_string(errors, data, "timestamp", max_length=40)
    if stamp is not None and not _is_timestamp(stamp):
        errors.append("timestamp: must be an RFC 3339 UTC time ending in 'Z'")

    outcome = data["verdict"]
    severity = data["severity"]
    if outcome not in VERDICTS:
        errors.append(f"verdict: must be one of {', '.join(VERDICTS)}")
    if severity not in SEVERITIES:
        errors.append(f"severity: must be one of {', '.join(SEVERITIES)}")
    if outcome in VERDICTS and severity in SEVERITIES:
        if outcome == "pass" and severity != "info":
            errors.append("severity: a pass verdict must have severity 'info'")
        if outcome != "pass" and severity == "info":
            errors.append("severity: a warn or fail verdict must be minor, major or blocker")

    if "level" in data and data["level"] not in LEVELS:
        errors.append(f"level: must be one of {', '.join(LEVELS)}")
    if "layer" in data and data["layer"] not in LAYERS:
        errors.append(f"layer: must be one of {', '.join(LAYERS)}")
    if "applicable" in data:
        applicable = data["applicable"]
        if not isinstance(applicable, bool):
            errors.append("applicable: expected boolean")
        elif not applicable and outcome != "pass":
            errors.append("applicable: a not-applicable answer must have verdict 'pass'")
    if "run_id" in data:
        _check_string(errors, {"run_id": data["run_id"]}, "run_id", min_length=1, max_length=100)
    if "plugin_version" in data:
        version_text = _check_string(
            errors, {"plugin_version": data["plugin_version"]}, "plugin_version", max_length=40
        )
        if (
            version_text is not None
            and re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", version_text) is None
        ):
            errors.append("plugin_version: must look like 0.4.0")
    return errors


@dataclass(frozen=True, slots=True, kw_only=True)
class TasteVerdict:
    """One design-perception verdict, schema version 1.

    `route` and `screenshot_ref` are always written (as null when absent); the
    optional fields are written only when set.
    """

    rule_id: str
    skill: str
    severity: Severity
    component: str
    route: str | None
    screenshot_ref: str | None
    verdict: VerdictOutcome
    rationale: str
    timestamp: str
    schema_version: int = SCHEMA_VERSION
    level: Level | None = None
    layer: Layer | None = None
    applicable: bool = True
    run_id: str | None = None
    plugin_version: str | None = None

    def __post_init__(self) -> None:
        errors = validate_verdict(self.to_dict())
        if errors:
            raise VerdictError(errors)

    def to_dict(self) -> dict[str, Any]:
        """Return the JSON object for this verdict, required fields first."""
        out: dict[str, Any] = {
            "schema_version": self.schema_version,
            "rule_id": self.rule_id,
            "skill": self.skill,
            "severity": self.severity,
            "component": self.component,
            "route": self.route,
            "screenshot_ref": self.screenshot_ref,
            "verdict": self.verdict,
            "rationale": self.rationale,
            "timestamp": self.timestamp,
        }
        if self.level is not None:
            out["level"] = self.level
        if self.layer is not None:
            out["layer"] = self.layer
        if not self.applicable:
            out["applicable"] = False
        if self.run_id is not None:
            out["run_id"] = self.run_id
        if self.plugin_version is not None:
            out["plugin_version"] = self.plugin_version
        return out

    def to_json_line(self) -> str:
        """Return the verdict as one compact JSON line (no trailing newline)."""
        return json.dumps(self.to_dict(), ensure_ascii=False, separators=(",", ":"))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Self:
        """Build a verdict from a decoded JSON object, raising VerdictError if invalid."""
        errors = validate_verdict(data)
        if errors:
            raise VerdictError(errors)
        return cls(
            schema_version=data["schema_version"],
            rule_id=data["rule_id"],
            skill=data["skill"],
            severity=data["severity"],
            component=data["component"],
            route=data["route"],
            screenshot_ref=data["screenshot_ref"],
            verdict=data["verdict"],
            rationale=data["rationale"],
            timestamp=data["timestamp"],
            level=data.get("level"),
            layer=data.get("layer"),
            applicable=data.get("applicable", True),
            run_id=data.get("run_id"),
            plugin_version=data.get("plugin_version"),
        )

    @classmethod
    def from_json_line(cls, line: str) -> Self:
        """Parse one JSONL line into a verdict, raising VerdictError if it is not valid."""
        try:
            data = json.loads(line)
        except json.JSONDecodeError as exc:
            raise VerdictError([f"not valid JSON: {exc.msg}"]) from exc
        if not isinstance(data, Mapping):
            raise VerdictError(["verdict must be a JSON object"])
        return cls.from_dict(data)
