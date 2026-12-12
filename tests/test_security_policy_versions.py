"""Security policy must name the current release line as supported."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_security_policy_supports_current_minor() -> None:
    version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
    major, minor = version.split(".")[:2]
    line = f"{major}.{minor}.x"

    policy = (ROOT / "SECURITY.md").read_text()
    start = policy.index("## Supported Versions")
    end = policy.index("\n## ", start + 1)
    table = policy[start:end]

    supported = re.findall(r"^\|\s*(\S+)\s*\|\s*:white_check_mark:\s*\|\s*$", table, re.MULTILINE)
    assert line in supported, (
        f"SECURITY.md lists {supported or 'nothing'} as supported, "
        f"but the current release line is {line}; update the supported-versions table"
    )
