"""Regression checks for published install snippets."""

from __future__ import annotations

import re
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DOCS_DIR = ROOT_DIR / "site" / "content" / "docs"
README_PATH = ROOT_DIR / "README.md"
THREAD_SAFETY_PATH = DOCS_DIR / "about" / "thread-safety.md"

STALE_INSTALL_PATTERN = re.compile(r"pip install (?:[a-z0-9_-]+ )*kida(?:\[perf\])?(?:\s|$)")
FRAMEWORK_GUIDES = {
    "tutorials/flask-integration.md": "flask",
    "tutorials/django-integration.md": "django",
    "tutorials/starlette-integration.md": "fastapi",
}


def test_published_docs_use_distribution_package_name() -> None:
    """Current docs should install the published package, not the import package."""
    offenders: list[str] = []
    for doc_path in DOCS_DIR.rglob("*.md"):
        text = doc_path.read_text(encoding="utf-8")
        if STALE_INSTALL_PATTERN.search(text):
            offenders.append(str(doc_path.relative_to(ROOT_DIR)))

    assert offenders == []


def test_framework_guides_keep_horizontal_quickstart_contract() -> None:
    """Framework entry points retain the 3.14, migration, and fragment path."""
    for relative_path, package in FRAMEWORK_GUIDES.items():
        text = (DOCS_DIR / relative_path).read_text(encoding="utf-8")

        assert "Python 3.14" in text[:800]
        assert f"uv add {package}" in text
        assert "coming-from-jinja2" in text[:1_200]
        assert "block-scoped" in text[:1_200]
        assert "{% def " in text
        assert '<form method="post"' in text
        assert "render_block(" in text


def test_flask_tutorial_documents_opt_in_call_validation() -> None:
    """The Flask guide makes component validation opt-in and shows both paths."""
    text = (DOCS_DIR / "tutorials" / "flask-integration.md").read_text(encoding="utf-8")

    assert "Call-site validation is opt-in" in text
    assert "`validate_calls` defaults to `False`" in text
    assert "init_kida(app, validate_calls=True)" in text
    assert "kida check templates/ --validate-calls" in text
    assert "compile-time diagnostics" in text


def test_free_threading_badge_links_to_tested_support_contract() -> None:
    """The public no-GIL badge retains its evidence and limitation contract."""
    readme = README_PATH.read_text(encoding="utf-8")
    thread_safety = THREAD_SAFETY_PATH.read_text(encoding="utf-8")

    assert "Python%203.14t-no--GIL%20tested" in readme
    assert "/docs/about/thread-safety/#tested-support-status" in readme
    assert "## Tested Support Status" in thread_safety

    for evidence in (
        "PYTHON_GIL=0",
        "every pull request",
        "25 consecutive seeds",
        "10,000 barrier-synchronized operations",
        "ThreadSanitizer",
        "`Py_DEBUG`",
        "does not turn the sandbox or Python process into a security boundary",
    ):
        assert evidence in thread_safety


def test_agent_prompt_keeps_the_amp_example_inside_markdown() -> None:
    guide = (DOCS_DIR / "tutorials/agent-integration.md").read_text(encoding="utf-8")
    prompt = guide.split("### Claude\n", 1)[1].split("### GitHub Copilot", 1)[0]
    lines = [line for line in prompt.splitlines() if line.startswith(("```", "~~~"))]
    assert lines == ["~~~markdown", "```amp:code-review", "```", "~~~"]
