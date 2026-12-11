"""Contract tests for the frozen taste verdict v1 format: schema, examples, dataclass."""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from kida.taste import (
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

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "schemas" / "taste" / "v1"
SCHEMA = json.loads((SCHEMA_DIR / "verdict.schema.json").read_text(encoding="utf-8"))
VALID = sorted((SCHEMA_DIR / "examples" / "valid").glob("*.json"))
INVALID = sorted((SCHEMA_DIR / "examples" / "invalid").glob("*.json"))

# Rules JSON Schema cannot express; only kida.taste enforces them.
PYTHON_ONLY = {"rule-id-skill-mismatch"}


def _type_ok(value: object, expected: str) -> bool:
    match expected:
        case "string":
            return isinstance(value, str)
        case "null":
            return value is None
        case "boolean":
            return isinstance(value, bool)
        case "integer":
            return isinstance(value, int) and not isinstance(value, bool)
        case "object":
            return isinstance(value, dict)
    raise AssertionError(f"unsupported type keyword {expected}")


def _schema_errors(value: Any, schema: Mapping[str, Any]) -> list[str]:
    """A tiny JSON Schema checker covering exactly the keywords the v1 schema uses."""
    errors: list[str] = []
    if "const" in schema and (
        value != schema["const"] or isinstance(value, bool) != isinstance(schema["const"], bool)
    ):
        errors.append(f"const {schema['const']!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"enum {schema['enum']!r}")
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(value, name) for name in types):
            errors.append(f"type {types!r}")
    if isinstance(value, str):
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"pattern {schema['pattern']!r}")
        if len(value) < schema.get("minLength", 0):
            errors.append("minLength")
        if len(value) > schema.get("maxLength", 10**9):
            errors.append("maxLength")
    if isinstance(value, dict):
        errors.extend(f"required {key}" for key in schema.get("required", []) if key not in value)
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            errors.extend(f"unknown {key}" for key in value if key not in props)
        for key, sub in props.items():
            if key in value:
                errors.extend(f"{key}: {e}" for e in _schema_errors(value[key], sub))
    for sub in schema.get("allOf", []):
        errors.extend(_schema_errors(value, sub))
    if "if" in schema:
        branch = "then" if not _schema_errors(value, schema["if"]) else "else"
        if branch in schema:
            errors.extend(_schema_errors(value, schema[branch]))
    return errors


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_schema_is_frozen_v1_and_matches_python_constants() -> None:
    assert SCHEMA["$schema"] == "https://json-schema.org/draft/2020-12/schema"
    assert SCHEMA["$id"].endswith("/schemas/taste/v1/verdict.schema.json")
    assert SCHEMA["additionalProperties"] is False
    assert SCHEMA["properties"]["schema_version"] == {
        "const": SCHEMA_VERSION,
        "description": SCHEMA["properties"]["schema_version"]["description"],
    }
    assert SCHEMA["required"] == [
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
    ]
    props = SCHEMA["properties"]
    assert tuple(props["verdict"]["enum"]) == VERDICTS
    assert tuple(props["severity"]["enum"]) == SEVERITIES
    assert tuple(props["level"]["enum"]) == LEVELS
    assert tuple(props["layer"]["enum"]) == LAYERS
    assert set(props) == set(SCHEMA["required"]) | {
        "level",
        "layer",
        "applicable",
        "run_id",
        "plugin_version",
    }


@pytest.mark.parametrize("path", VALID, ids=lambda p: p.stem)
def test_valid_examples_pass_schema_and_python(path: Path) -> None:
    data = _load(path)
    assert _schema_errors(data, SCHEMA) == []
    assert validate_verdict(data) == []
    verdict = TasteVerdict.from_dict(data)
    assert verdict.to_dict() == data
    assert TasteVerdict.from_json_line(verdict.to_json_line()) == verdict


@pytest.mark.parametrize("path", INVALID, ids=lambda p: p.stem)
def test_invalid_examples_fail_python_and_schema(path: Path) -> None:
    data = _load(path)
    assert validate_verdict(data), "kida.taste must reject this example"
    with pytest.raises(VerdictError):
        TasteVerdict.from_dict(data)
    if path.stem in PYTHON_ONLY:
        assert _schema_errors(data, SCHEMA) == []
    else:
        assert _schema_errors(data, SCHEMA), "the schema must reject this example"


def test_examples_cover_every_outcome_and_both_null_paths() -> None:
    valid = [_load(path) for path in VALID]
    assert {item["verdict"] for item in valid} == set(VERDICTS)
    assert any(item["route"] is None for item in valid)
    assert any(item["screenshot_ref"] is None for item in valid)
    assert any(item.get("applicable") is False for item in valid)


def test_non_object_is_rejected() -> None:
    assert validate_verdict([]) == ["verdict must be a JSON object"]
    with pytest.raises(VerdictError):
        TasteVerdict.from_json_line("[]")
    with pytest.raises(VerdictError):
        TasteVerdict.from_json_line("{not json")


def test_construction_validates() -> None:
    with pytest.raises(VerdictError, match="before the dot"):
        TasteVerdict(
            rule_id="hierarchy.first-glance",
            skill="typography",
            severity="minor",
            component="header",
            route=None,
            screenshot_ref=None,
            verdict="warn",
            rationale="x",
            timestamp=now_timestamp(),
        )


def test_now_timestamp_is_schema_valid() -> None:
    assert re.search(SCHEMA["properties"]["timestamp"]["pattern"], now_timestamp())


def test_impossible_calendar_date_is_rejected() -> None:
    data = _load(VALID[0])
    data["timestamp"] = "2026-02-31T10:00:00Z"
    assert any("timestamp" in error for error in validate_verdict(data))


def test_bool_is_not_schema_version() -> None:
    data = _load(VALID[0])
    data["schema_version"] = True
    assert any("schema_version" in error for error in validate_verdict(data))
