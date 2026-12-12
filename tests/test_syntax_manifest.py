"""Contracts for ``kida syntax`` and ``dialect_digest``."""

from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import kida.parser.statements as statements
from kida.cli import main
from kida.dialect_manifest import (
    PROMPT_LINE_BUDGET,
    SYNTAX_SCHEMA,
    canonical_json,
    dialect_digest,
    render_prompt,
    render_syntax_json,
    syntax_document,
)
from kida.environment.core import Environment
from kida.environment.filters import DEFAULT_FILTERS
from kida.environment.globals import HTMX_GLOBALS
from kida.environment.tests import DEFAULT_TESTS
from kida.exceptions import ErrorCode
from kida.parser.errors import JINJA2_TRAPS, TAG_SHAPE_TRAPS

ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "tests" / "fixtures" / "syntax" / "kida.syntax.v1.json"
PROMPT = ROOT / "tests" / "fixtures" / "syntax" / "prompt.txt"
SCHEMA_PATH = ROOT / "schemas" / "syntax" / "v1" / "syntax.schema.json"

# Update this in the same change as the snapshot. A snapshot edit that leaves
# this hex alone fails, which is the point.
SYNTAX_DIGEST = "e713987ef033443ad0c7b8fb362dee9f0cab336e1ff6298054cef946f09f06f5"


def test_every_statement_filter_and_test_has_an_entry() -> None:
    document = syntax_document()
    assert {row["name"] for row in document["statements"]} == set(statements._BLOCK_PARSERS)
    assert {row["name"] for row in document["filters"]} == set(DEFAULT_FILTERS)
    assert {row["name"] for row in document["tests"]} == set(DEFAULT_TESTS)
    assert {row["name"] for row in document["globals"]} == set(Environment().globals)
    assert {row["code"] for row in document["errors"]} == {code.value for code in ErrorCode}
    keyword_names = {row["name"] for row in document["traps"] if row["kind"] == "keyword"}
    shape_keys = {
        (row["name"], row["shape"]) for row in document["traps"] if row["kind"] == "shape"
    }
    assert keyword_names == set(JINJA2_TRAPS)
    assert shape_keys == {(trap.tag, trap.shape) for trap in TAG_SHAPE_TRAPS.values()}
    assert set(HTMX_GLOBALS) <= {row["name"] for row in document["globals"]}


def test_closers_come_from_parser_methods() -> None:
    by_name = {row["name"]: row for row in syntax_document()["statements"]}
    assert by_name["if"]["closer"] == "{% end %}"
    assert by_name["def"]["closer"] == "{% end %}"
    assert by_name["trans"]["closer"] == "{% end %}"
    assert by_name["raw"]["closer"] == "{% endraw %}"
    assert by_name["break"]["closer"] is None
    assert by_name["include"]["closer"] is None
    assert by_name["set"]["closer"] is None
    assert {row["closer"] for row in by_name.values()} == {None, "{% end %}", "{% endraw %}"}
    for row in by_name.values():
        assert "{%" in row["arguments"]


def test_errors_carry_docs_urls() -> None:
    for row in syntax_document()["errors"]:
        code = ErrorCode[row["name"]]
        assert row["code"] == code.value
        assert row["docs_url"] == code.docs_url
        assert row["docs_url"].startswith("https://")


def test_syntax_json_is_byte_stable_and_matches_snapshot(capsys) -> None:
    assert main(["syntax", "--json"]) == 0
    first = capsys.readouterr().out
    assert main(["syntax", "--json"]) == 0
    second = capsys.readouterr().out
    assert first == second
    assert first == SNAPSHOT.read_text(encoding="utf-8")
    assert first.endswith("\n")
    assert not first.endswith("\n\n")
    assert "timestamp" not in first
    assert render_syntax_json() == first


def test_digest_pin_matches_snapshot_and_generator() -> None:
    raw = SNAPSHOT.read_bytes()
    assert raw.endswith(b"\n")
    document = json.loads(raw)
    assert re.fullmatch(r"[0-9a-f]{64}", SYNTAX_DIGEST)
    assert dialect_digest(document) == SYNTAX_DIGEST
    assert dialect_digest() == SYNTAX_DIGEST
    assert canonical_json(document).encode("utf-8") != raw


def test_prompt_stays_within_budget_and_matches_snapshot(capsys) -> None:
    assert main(["syntax", "--prompt"]) == 0
    text = capsys.readouterr().out
    assert text == render_prompt()
    assert text == PROMPT.read_text(encoding="utf-8")
    lines = text.splitlines()
    assert len(lines) <= PROMPT_LINE_BUDGET
    assert text.endswith("\n")
    statement_at = text.index("Statements:")
    head = text[:statement_at]
    assert "Traps:" in head
    assert 'include "x.html"' in head
    assert "{% end %}" in head
    assert "namespace()" in head
    assert "kida components <root> --json" in head
    assert SYNTAX_SCHEMA in text or "kida.syntax/1" in text


def test_snapshot_validates_against_schema() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    document = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    assert schema["$id"].endswith("/schemas/syntax/v1/syntax.schema.json")
    assert schema["properties"]["schema"]["const"] == SYNTAX_SCHEMA
    assert _schema_errors(document, schema, schema) == []
    extra = dict(document)
    extra["generated_at"] = "2026-01-01T00:00:00Z"
    assert _schema_errors(extra, schema, schema)
    missing = dict(document)
    del missing["statements"]
    assert _schema_errors(missing, schema, schema)


def test_generator_is_imported_only_by_the_cli() -> None:
    root = ROOT / "src" / "kida"
    importers = [
        path.relative_to(ROOT).as_posix()
        for path in sorted(root.rglob("*.py"))
        if path.name != "dialect_manifest.py"
        and any(
            isinstance(node, ast.ImportFrom) and node.module == "kida.dialect_manifest"
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        )
    ]
    assert importers == ["src/kida/_cli/syntax.py", "src/kida/_cli/version.py"]


def test_import_kida_does_not_load_the_manifest() -> None:
    code = """
import json
import sys
import kida
print(json.dumps({
    "manifest": "kida.dialect_manifest" in sys.modules,
    "syntax": "kida._cli.syntax" in sys.modules,
}))
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(result.stdout)
    assert payload == {"manifest": False, "syntax": False}


def test_version_text_does_not_load_the_manifest() -> None:
    code = """
import sys
from kida.cli import main
status = main(["--version"])
print(status)
print("kida.dialect_manifest" in sys.modules)
"""
    result = subprocess.run(
        [sys.executable, "-c", code],
        check=True,
        capture_output=True,
        text=True,
    )
    assert result.stdout.splitlines()[-2:] == ["0", "False"]


def _type_ok(value: object, expected: str) -> bool:
    if expected == "string":
        return isinstance(value, str)
    if expected == "null":
        return value is None
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    raise AssertionError(f"unsupported type keyword {expected}")


def _schema_errors(value: Any, schema: Mapping[str, Any], root: Mapping[str, Any]) -> list[str]:
    if "$ref" in schema:
        name = schema["$ref"].removeprefix("#/$defs/")
        return _schema_errors(value, root["$defs"][name], root)
    if "const" in schema and value != schema["const"]:
        return [f"const {schema['const']!r}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"enum {schema['enum']!r}"]
    if "type" in schema:
        types = schema["type"] if isinstance(schema["type"], list) else [schema["type"]]
        if not any(_type_ok(value, name) for name in types):
            return [f"type {types!r}"]
    errors: list[str] = []
    if isinstance(value, str):
        if "pattern" in schema and re.search(schema["pattern"], value) is None:
            errors.append(f"pattern {schema['pattern']!r}")
        if len(value) < schema.get("minLength", 0):
            errors.append("minLength")
    if isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            errors.append("minItems")
        item_schema = schema.get("items")
        if isinstance(item_schema, Mapping):
            for index, item in enumerate(value):
                errors.extend(
                    f"[{index}]: {error}" for error in _schema_errors(item, item_schema, root)
                )
    if isinstance(value, dict):
        errors.extend(f"required {key}" for key in schema.get("required", []) if key not in value)
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            errors.extend(f"unknown {key}" for key in value if key not in props)
        for key, sub in props.items():
            if key in value:
                errors.extend(f"{key}: {error}" for error in _schema_errors(value[key], sub, root))
    return errors
