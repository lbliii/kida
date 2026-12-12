"""depends_on() reports context reads, not names the template assigns."""

from __future__ import annotations

from kida import Environment


def _deps(source: str) -> frozenset[str]:
    return Environment().from_string(source).depends_on()


class TestSelfAssignedNamesAreNotContextReads:
    """Names bound by the template are not outside context dependencies."""

    def test_let_hides_later_reads(self) -> None:
        deps = _deps("{% let label = user.name %}{{ label }}")
        assert deps == frozenset({"user.name"})

    def test_set_hides_later_reads(self) -> None:
        deps = _deps("{% set label = user.name %}{{ label }}")
        assert deps == frozenset({"user.name"})

    def test_set_hides_later_attribute_reads(self) -> None:
        deps = _deps("{% set author = page.author %}{{ author.name }}")
        assert deps == frozenset({"page.author"})

    def test_set_unpack_hides_later_reads(self) -> None:
        deps = _deps("{% set first, second = pair %}{{ first }}{{ second }}")
        assert deps == frozenset({"pair"})

    def test_for_loop_target_is_not_a_context_read(self) -> None:
        deps = _deps("{% for item in items %}{{ item.name }}{% end %}")
        assert deps == frozenset({"items"})

    def test_with_binding_is_not_a_context_read(self) -> None:
        deps = _deps("{% with page.author as author %}{{ author.name }}{% end %}")
        assert deps == frozenset({"page.author"})

    def test_def_param_is_not_a_context_read(self) -> None:
        deps = _deps("{% def card(item) %}{{ item.title }}{{ site.name }}{% end %}")
        assert deps == frozenset({"site.name"})

    def test_call_slot_binding_is_not_a_context_read(self) -> None:
        """Slot let: names come from the component, not the outside context."""
        source = (
            "{% def card() %}"
            "{% slot header let:title=page.heading %}{{ title }}{% end %}"
            "{% end %}"
            "{% call card() %}"
            "{% slot header %}{{ title }}-{{ page.title }}{% end %}"
            "{% end %}"
        )
        deps = _deps(source)
        assert "title" not in deps
        assert "page.heading" in deps
        assert "page.title" in deps

    def test_slot_default_body_reads_outer_context_not_binding(self) -> None:
        source = (
            "{% def card(user) %}"
            "{% slot body let:item=user %}{{ item.name }}-{{ site.name }}{% end %}"
            "{% end %}"
        )
        assert _deps(source) == frozenset({"site.name"})

    def test_read_before_assignment_still_counts(self) -> None:
        """A use before the assignment still reads the outside context."""
        deps = _deps("{{ title }}{% set title = page.value %}{{ title }}")
        assert deps == frozenset({"title", "page.value"})

    def test_let_read_before_assignment_still_counts(self) -> None:
        deps = _deps("{{ counter }}{% let counter = 0 %}")
        assert deps == frozenset({"counter"})

    def test_assignment_inside_conditional_does_not_hide_later_read(self) -> None:
        """A branch that may not run does not erase a later context read."""
        deps = _deps("{% if show %}{% set label = page.title %}{% end %}{{ label }}")
        assert "show" in deps
        assert "page.title" in deps
        assert "label" in deps

    def test_call_inside_block_uses_def_slot_bindings(self) -> None:
        """A call inside a block still sees slot bindings from the template def."""
        source = (
            "{% def card() %}"
            "{% slot header let:title=page.heading %}{{ title }}{% end %}"
            "{% end %}"
            "{% block content %}"
            "{% call card() %}{% slot header %}{{ title }}-{{ page.title }}{% end %}{% end %}"
            "{% end %}"
        )
        deps = _deps(source)
        assert "title" not in deps
        assert "page.heading" in deps
        assert "page.title" in deps

    def test_let_inside_block_hides_later_reads_in_that_block(self) -> None:
        deps = _deps("{% block content %}{% let label = page.title %}{{ label }}{% end %}")
        assert deps == frozenset({"page.title"})
