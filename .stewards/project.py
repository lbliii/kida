# Shared steward generator (kida lineage); candidate for a shared package.
"""Render compact AGENTS.md maps from the steward manifest."""

from __future__ import annotations

import argparse
import sys
import tomllib
from pathlib import Path

MARKER = "<!-- generated from .stewards/manifest.toml — edit the manifest, not this file -->"


def load_manifest(path: Path) -> dict:
    with path.open("rb") as stream:
        return tomllib.load(stream)


def _section(output: list[str], heading: str, items: list[str]) -> None:
    if not items:
        return
    output.extend(["", f"## {heading}", ""])
    output.extend(f"- {item}" for item in items)


def _owns_line(owns: dict) -> str | None:
    parts: list[str] = []
    for key in ("code", "tests", "docs"):
        values = owns.get(key) or []
        if values:
            formatted = ", ".join(f"`{value}`" for value in values)
            parts.append(f"{key}: {formatted}")
    if not parts:
        return None
    return "Owns: " + " · ".join(parts)


def _invariant_line(invariant: dict, checks: dict[str, dict]) -> str:
    statement = invariant["statement"]
    if invariant.get("verification") == "machine":
        check_id = invariant.get("enforced_by", "?")
        invoke = checks.get(check_id, {}).get("invoke")
        proof = f"`{invoke}`" if invoke else f"`{check_id}`"
    else:
        proof = "none"
    return f"- {statement} — {proof}"


def render_node(steward: dict, invariants: list[dict], checks: dict[str, dict]) -> str:
    output = [MARKER, "", f"# Steward: {steward['id']}", ""]
    owns = _owns_line(steward.get("owns", {}))
    if owns:
        output.append(owns)
    output.extend(_invariant_line(invariant, checks) for invariant in invariants)
    output.extend(f"- {item}" for item in steward.get("guardrails", []))
    return "\n".join(output).rstrip() + "\n"


def render_root(data: dict) -> str:
    output = [
        MARKER,
        "",
        f"# Agent Constitution — {data.get('network', 'repository')}",
        "",
        "Ordinary work: this map plus the scoped map on the path you change.",
        "Do not open `.stewards/PROTOCOL.md` or `.stewards/manifest.toml` unless the task "
        "is an explicit review/audit or steward-network maintenance.",
    ]
    _section(output, "Commands", data.get("commands", []))
    _section(output, "Gotchas", data.get("gotchas", []))
    _section(output, "Pointers", data.get("pointers", []))
    return "\n".join(output).rstrip() + "\n"


def build_maps(data: dict) -> dict[str, str]:
    stewards = data.get("steward", [])
    grouped: dict[str, list[dict]] = {}
    for invariant in data.get("invariant", []):
        grouped.setdefault(invariant.get("steward", ""), []).append(invariant)
    checks = data.get("check", {})
    maps: dict[str, str] = {}
    for steward in stewards:
        if steward["id"] == "root":
            maps[steward["path"]] = render_root(data)
        else:
            maps[steward["path"]] = render_node(
                steward,
                grouped.get(steward["id"], []),
                checks,
            )
    return maps


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", type=Path, default=Path(__file__).parents[1])
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--print", dest="print_id")
    args = parser.parse_args()
    repo = args.repo.resolve()
    manifest = args.manifest or repo / ".stewards" / "manifest.toml"
    data = load_manifest(manifest)
    maps = build_maps(data)
    if args.print_id:
        steward = next(
            (item for item in data.get("steward", []) if item["id"] == args.print_id), None
        )
        if not steward:
            sys.stderr.write(f"unknown steward: {args.print_id}\n")
            return 2
        sys.stdout.write(maps[steward["path"]])
        return 0
    stale = [
        path
        for path, content in maps.items()
        if not (repo / path).exists() or (repo / path).read_text() != content
    ]
    if args.check:
        if stale:
            sys.stdout.write("STALE maps: " + ", ".join(stale) + "\n")
            return 1
        sys.stdout.write(f"OK all {len(maps)} maps current.\n")
        return 0
    for path, content in maps.items():
        target = repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    sys.stdout.write(f"projected {len(maps)} maps ({len(stale)} changed).\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
