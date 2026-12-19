"""Exercise the bundled hook against the installed Kida CLI."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "plugins/kida-verify"
CONFIG = ".kida-verify.json"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    project = tmp_path / "a project"
    project.mkdir()
    (project / ".git").mkdir()
    templates = project / "templates"
    templates.mkdir()
    (templates / "card.kida").write_text(
        "{% def card(title: str) %}<h1>{{ title }}</h1>{% end %}", encoding="utf-8"
    )
    (templates / "page.html").write_text(
        '{% from "card.kida" import card %}{{ card(title="Hello") }}', encoding="utf-8"
    )
    configure(project)
    return project


def configure(project: Path, **overrides: object) -> None:
    (project / CONFIG).write_text(
        json.dumps({"target": "templates", **overrides}), encoding="utf-8"
    )


def invoke(cwd: Path, *args: str, payload: dict | str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-I", str(PLUGIN / "hooks/verify.py"), *args],
        cwd=cwd,
        input=json.dumps(payload) if isinstance(payload, dict) else payload,
        env={**os.environ, "PATH": str(Path(sys.executable).parent) + os.pathsep + os.defpath},
        capture_output=True,
        encoding="utf-8",
        timeout=25,
        check=False,
    )


def stop(project: Path, *, retry: bool = False) -> subprocess.CompletedProcess[str]:
    payload = {"hook_event_name": "Stop", "cwd": str(project), "stop_hook_active": retry}
    return invoke(project, "--hook", payload=payload)


def test_install_manifests_agree() -> None:
    for path, source in (
        (
            ROOT / ".agents/plugins/marketplace.json",
            {"source": "local", "path": "./plugins/kida-verify"},
        ),
        (ROOT / ".claude-plugin/marketplace.json", "./plugins/kida-verify"),
    ):
        market = json.loads(path.read_text())
        assert market["name"] == "kida"
        assert market["plugins"][0]["name"] == "kida-verify"
        assert market["plugins"][0]["source"] == source
    claude = json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text())
    codex = json.loads((PLUGIN / "plugin.json").read_text())
    assert claude["name"] == codex["name"] == "kida-verify"
    assert claude["version"] == codex["version"]
    assert (PLUGIN / codex["extensions"]["com.openai"]["hooks"]).is_file()
    assert (PLUGIN / "skills/verify-kida/SKILL.md").is_file()


def test_opt_out_and_nested_worktree(project: Path) -> None:
    child = project / "nested"
    child.mkdir()
    (child / ".git").write_text("gitdir: /elsewhere\n", encoding="utf-8")
    (project / CONFIG).write_text("{bad json", encoding="utf-8")
    assert stop(project).returncode == 2
    result = stop(child)
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    result = invoke(child)
    assert result.returncode == 1
    assert "Configure a template directory first" in result.stderr


def test_valid_project_silent_in_hook_and_clear_in_ci(project: Path) -> None:
    result = stop(project / "templates")
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
    result = invoke(project)
    assert result.returncode == 0
    assert "Kida template and component-call checks passed" in result.stdout


def test_real_component_failure_stops_once_without_hiding_residual_failure(project: Path) -> None:
    (project / "templates/page.html").write_text(
        '{% from "card.kida" import card %}{{ card(label="Hello") }}', encoding="utf-8"
    )
    first = stop(project)
    assert first.returncode == 2
    assert "K-CMP-001" in first.stderr
    assert "page.html" in first.stderr
    second = stop(project, retry=True)
    assert second.returncode == 0
    assert "K-CMP-001" in json.loads(second.stdout)["systemMessage"]
    assert invoke(project).returncode == 1


def test_real_kida_syntax_failure(project: Path) -> None:
    (project / "templates/page.html").write_text("{% if true %}", encoding="utf-8")
    result = stop(project)
    assert result.returncode == 2
    assert "page.html" in result.stderr


def test_strict_is_opt_in(project: Path) -> None:
    configure(project, strict=True)
    result = invoke(project)
    assert result.returncode == 1
    assert "strict" in result.stderr and "{% end %}" in result.stderr


def test_wrong_target_is_not_reported_as_passing(project: Path) -> None:
    (project / "empty").mkdir()
    configure(project, target="empty")
    result = invoke(project)
    assert result.returncode == 1
    assert "contains no .html or .kida" in result.stderr

    configure(project, target="../another-project")
    result = invoke(project)
    assert result.returncode == 1
    assert "within the configured project" in result.stderr


def test_invalid_stop_payload_does_not_run_check(project: Path) -> None:
    (project / CONFIG).write_text("invalid", encoding="utf-8")
    result = invoke(project, "--hook", payload="not JSON")
    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")
