"""Markup.split family keeps Markup pieces without probing __html__."""

from __future__ import annotations

from kida import Environment, Markup


def test_markup_split_returns_markup_pieces() -> None:
    parts = Markup("<b>a</b> <i>b</i>").split()
    assert parts == [Markup("<b>a</b>"), Markup("<i>b</i>")]
    assert all(type(part) is Markup for part in parts)
    assert all(isinstance(part, Markup) for part in parts)


def test_markup_split_join_does_not_escape_pieces() -> None:
    joined = Markup(" ").join(Markup("<b>a</b> <b>c</b>").split())
    assert str(joined) == "<b>a</b> <b>c</b>"
    assert isinstance(joined, Markup)


def test_markup_split_honors_separator_and_maxsplit() -> None:
    assert Markup("a,b,c").split(",") == [Markup("a"), Markup("b"), Markup("c")]
    assert Markup("a,b,c").split(",", 1) == [Markup("a"), Markup("b,c")]
    assert Markup("a,,b").split(",") == [Markup("a"), Markup(""), Markup("b")]


def test_markup_rsplit_and_splitlines_return_markup() -> None:
    assert Markup("a,b,c").rsplit(",", 1) == [Markup("a,b"), Markup("c")]
    assert Markup("a\nb\n").splitlines() == [Markup("a"), Markup("b")]
    assert Markup("a\nb\n").splitlines(keepends=True) == [Markup("a\n"), Markup("b\n")]


def test_markup_split_does_not_call_markup_new(monkeypatch) -> None:
    calls = {"n": 0}
    original = Markup.__new__

    def counting_new(cls, value: object = ""):
        calls["n"] += 1
        return original(cls, value)

    safe = Markup("one two three")
    monkeypatch.setattr(Markup, "__new__", counting_new)
    parts = safe.split()
    assert [str(part) for part in parts] == ["one", "two", "three"]
    assert calls["n"] == 0


def test_template_markup_split_join_filter_stringifies_pieces() -> None:
    # The join filter concatenates str(piece) values, so autoescape still
    # applies to the joined result. Callers that need safe concatenation
    # use Markup.join on the split pieces.
    env = Environment()
    tmpl = env.from_string("{{ html.split() | join(' ') }}")
    rendered = tmpl.render(html=Markup("<b>a</b> <i>b</i>"))
    assert rendered == "&lt;b&gt;a&lt;/b&gt; &lt;i&gt;b&lt;/i&gt;"
    assert str(Markup(" ").join(Markup("<b>a</b> <i>b</i>").split())) == "<b>a</b> <i>b</i>"
