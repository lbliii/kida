"""Analysis of {% extends %} does not load the parent unless asked."""

from __future__ import annotations

from kida import Environment
from kida.environment.loaders import DictLoader


class _TracingLoader:
    """Dict loader that records every template read."""

    def __init__(self, mapping: dict[str, str]) -> None:
        self._inner = DictLoader(mapping)
        self.calls: list[str] = []

    def get_source(self, name: str) -> tuple[str, str | None]:
        self.calls.append(name)
        return self._inner.get_source(name)

    def list_templates(self) -> list[str]:
        return self._inner.list_templates()


class TestExtendsAnalysisDoesNotLoadParent:
    def test_missing_loader_still_analyzes_the_child(self) -> None:
        template = Environment().from_string(
            '{% extends "base.html" %}{% block content %}{{ page.title }}{% end %}'
        )

        meta = template.template_metadata()

        assert meta is not None
        assert meta.extends == "base.html"
        assert set(meta.blocks) == {"content"}
        assert template.depends_on() == frozenset({"page.title"})

    def test_default_analysis_does_not_read_the_parent(self) -> None:
        loader = _TracingLoader(
            {
                "child.html": (
                    '{% extends "base.html" %}{% block content %}{{ page.title }}{% end %}'
                ),
                "base.html": "{% block content %}{% end %}{% block extra %}{{ site.name }}{% end %}",
            }
        )
        env = Environment(loader=loader)
        template = env.get_template("child.html")
        loader.calls.clear()

        meta = template.template_metadata()

        assert meta is not None
        assert set(meta.blocks) == {"content"}
        assert "site.name" not in template.depends_on()
        assert "base.html" not in loader.calls

    def test_follow_extends_loads_parent_blocks(self) -> None:
        loader = _TracingLoader(
            {
                "child.html": (
                    '{% extends "base.html" %}{% block content %}{{ page.title }}{% end %}'
                ),
                "base.html": "{% block content %}{% end %}{% block extra %}{{ site.name }}{% end %}",
            }
        )
        template = Environment(loader=loader).get_template("child.html")
        loader.calls.clear()

        followed = template.template_metadata(follow_extends=True)

        assert followed is not None
        assert set(followed.blocks) == {"content", "extra"}
        assert "site.name" in followed.blocks["extra"].depends_on
        assert "base.html" in loader.calls
        # The cached result stays the child on its own.
        own = template.template_metadata()
        assert own is not None
        assert set(own.blocks) == {"content"}

    def test_follow_extends_missing_parent_does_not_raise(self) -> None:
        env = Environment(loader=DictLoader({"child.html": '{% extends "missing.html" %}Hi'}))
        template = env.get_template("child.html")

        followed = template.template_metadata(follow_extends=True)

        assert followed is not None
        assert followed.extends == "missing.html"
        assert followed.blocks == {}

    def test_follow_extends_stops_on_a_cycle(self) -> None:
        env = Environment(
            loader=DictLoader(
                {
                    "a.html": '{% extends "b.html" %}{% block from_a %}A{% end %}',
                    "b.html": '{% extends "a.html" %}{% block from_b %}B{% end %}',
                }
            )
        )

        meta = env.get_template("a.html").template_metadata(follow_extends=True)

        assert meta is not None
        assert set(meta.blocks) == {"from_a", "from_b"}
