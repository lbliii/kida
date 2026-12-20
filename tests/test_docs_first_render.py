"""Run the published examples verbatim, including the edit between renders."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / "site" / "content"
START = CONTENT / "docs" / "get-started"


def _snippets(path: Path, language: str) -> list[str]:
    return re.findall(rf"```{language}\n(.*?)\n```", path.read_text(), re.DOTALL)


def _run(source: str, cwd: Path) -> str:
    result = subprocess.run(
        [sys.executable, "-c", source], cwd=cwd, check=True, capture_output=True, text=True
    )
    return result.stdout.strip()


@pytest.mark.parametrize("path", [ROOT / "README.md", CONTENT / "_index.md", START / "_index.md"])
def test_first_render(path: Path, tmp_path: Path) -> None:
    source = _snippets(path, "python")[0]
    expected = _snippets(path, "html")[0]
    assert _run(source, tmp_path) == expected == "<li>Fish &amp; Chips</li>"
    edited = source.replace("Fish & Chips", "<b>Soup</b>")
    assert _run(edited, tmp_path) == "<li>&lt;b&gt;Soup&lt;/b&gt;</li>"


def test_missing_name_and_reusable_dish(tmp_path: Path) -> None:
    first, component = _snippets(START / "_index.md", "python")
    with pytest.raises(subprocess.CalledProcessError) as error:
        _run(first.replace("name=dish", "dish=dish"), tmp_path)
    assert "UndefinedError" in error.value.stderr
    assert "Undefined variable 'name'" in error.value.stderr
    assert _run(component, tmp_path) == _snippets(START / "_index.md", "html")[-1]


def test_file_menu_and_fragment(tmp_path: Path) -> None:
    guide = START / "quickstart.md"
    template, full, fragment = _snippets(guide, "html")
    script, update = _snippets(guide, "python")
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "menu.html").write_text(template + "\n")
    assert _run(script + "\n" + update, tmp_path) == full + "\n" + fragment
