"""Tests for the first HTML example."""


def test_menu_output(example_app, capsys) -> None:
    example_app.main()
    assert capsys.readouterr().out.splitlines() == [
        "<li>Fish &amp; Chips</li>",
        "<li>&lt;b&gt;Soup&lt;/b&gt;</li>",
    ]
