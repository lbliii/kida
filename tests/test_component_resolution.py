"""Component resolution is deterministic: a name binds once, and edits are never served stale.

Covers the cases where the same component name lives in two files.
"""

from __future__ import annotations

import os
import time
import warnings
from pathlib import Path

import pytest

from kida import ChoiceLoader, DictLoader, Environment, FileSystemLoader
from kida.exceptions import ErrorCode, TemplateSyntaxError


def write(path: Path, source: str, *, mtime_ns: int | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(source)
    if mtime_ns is not None:
        os.utime(path, ns=(mtime_ns, mtime_ns))


class TestDuplicateDefinitions:
    """One name bound twice in one template is an error that names both sites."""

    @pytest.fixture
    def env(self, tmp_path: Path) -> Environment:
        write(tmp_path / "a.html", "{% def card() %}A{% end %}")
        write(tmp_path / "b.html", "{% def card() %}B{% end %}")
        return Environment(loader=FileSystemLoader(str(tmp_path)))

    def test_two_imports_of_the_same_name_name_both_files(self, env: Environment) -> None:
        source = "{% from 'a.html' import card %}\n{% from 'b.html' import card %}{{ card() }}"
        with pytest.raises(TemplateSyntaxError) as exc:
            env.from_string(source, name="page.html")
        text = str(exc.value)
        assert "'card'" in text
        assert "a.html" in text
        assert "b.html" in text
        assert "page.html" in text
        assert exc.value.lineno == 2
        assert exc.value.code is ErrorCode.COMPONENT_DUPLICATE_DEFINITION

    def test_import_and_local_def_conflict(self, env: Environment) -> None:
        source = "{% from 'a.html' import card %}{% def card() %}LOCAL{% end %}"
        with pytest.raises(TemplateSyntaxError, match=r"a\.html"):
            env.from_string(source, name="page.html")

    def test_def_defined_twice_conflicts(self, env: Environment) -> None:
        source = "{% def card() %}1{% end %}\n{% def card() %}2{% end %}"
        with pytest.raises(TemplateSyntaxError, match="line 1") as exc:
            env.from_string(source, name="page.html")
        assert exc.value.lineno == 2

    def test_module_import_alias_conflicts_with_def(self, env: Environment) -> None:
        source = "{% import 'a.html' as card %}{% def card() %}x{% end %}"
        with pytest.raises(TemplateSyntaxError, match="imported as a module"):
            env.from_string(source, name="page.html")

    def test_alias_resolves_the_conflict(self, env: Environment) -> None:
        source = (
            "{% from 'a.html' import card as card_a %}"
            "{% from 'b.html' import card as card_b %}"
            "{{ card_a() }}{{ card_b() }}"
        )
        assert env.from_string(source, name="page.html").render() == "AB"

    def test_importing_the_same_component_twice_is_not_a_conflict(self, env: Environment) -> None:
        source = "{% from 'a.html' import card %}{% from 'a.html' import card %}{{ card() }}"
        assert env.from_string(source, name="page.html").render() == "A"

    def test_different_names_from_one_template_are_fine(self, tmp_path: Path) -> None:
        write(tmp_path / "lib.html", "{% def a() %}A{% end %}{% def b() %}B{% end %}")
        env = Environment(loader=FileSystemLoader(str(tmp_path)))
        source = "{% from 'lib.html' import a %}{% from 'lib.html' import b %}{{ a() }}{{ b() }}"
        assert env.from_string(source, name="page.html").render() == "AB"

    def test_error_is_raised_through_get_template(self, tmp_path: Path) -> None:
        write(tmp_path / "a.html", "{% def card() %}A{% end %}")
        write(tmp_path / "b.html", "{% def card() %}B{% end %}")
        write(
            tmp_path / "page.html",
            "{% from 'a.html' import card %}{% from 'b.html' import card %}{{ card() }}",
        )
        env = Environment(loader=FileSystemLoader(str(tmp_path)))
        with pytest.raises(TemplateSyntaxError, match=r"page\.html"):
            env.get_template("page.html")

    def test_warn_mode_records_a_template_warning_and_keeps_last_wins(
        self, env: Environment
    ) -> None:
        env.duplicate_definitions = "warn"
        source = "{% from 'a.html' import card %}{% from 'b.html' import card %}{{ card() }}"
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            template = env.from_string(source, name="page.html")
        assert template.render() == "B"
        dup = [w for w in template.warnings if w.code is ErrorCode.COMPONENT_DUPLICATE_DEFINITION]
        assert len(dup) == 1
        assert "a.html" in dup[0].message
        assert "b.html" in dup[0].message

    def test_ignore_mode_keeps_the_old_silent_behavior(self, env: Environment) -> None:
        env.duplicate_definitions = "ignore"
        source = "{% from 'a.html' import card %}{% from 'b.html' import card %}{{ card() }}"
        template = env.from_string(source, name="page.html")
        assert template.render() == "B"
        assert not [
            w for w in template.warnings if w.code is ErrorCode.COMPONENT_DUPLICATE_DEFINITION
        ]

    def test_invalid_mode_is_rejected(self, env: Environment) -> None:
        env.duplicate_definitions = "loud"  # type: ignore[assignment]
        with pytest.raises(ValueError, match="duplicate_definitions"):
            env.from_string("{% def a() %}x{% end %}{% def a() %}y{% end %}", name="t")

    def test_bytecode_cache_hit_does_not_hide_the_conflict(self, tmp_path: Path) -> None:
        write(tmp_path / "a.html", "{% def card() %}A{% end %}")
        write(tmp_path / "b.html", "{% def card() %}B{% end %}")
        page = "{% from 'a.html' import card %}{% from 'b.html' import card %}{{ card() }}"
        write(tmp_path / "page.html", page)
        loose = Environment(
            loader=FileSystemLoader(str(tmp_path)),
            bytecode_cache=True,
            duplicate_definitions="ignore",
        )
        assert loose.get_template("page.html").render() == "B"
        strict = Environment(loader=FileSystemLoader(str(tmp_path)), bytecode_cache=True)
        with pytest.raises(TemplateSyntaxError, match="'card'"):
            strict.get_template("page.html")


class TestSourceStaleness:
    def test_edit_of_an_imported_component_is_picked_up(self, tmp_path: Path) -> None:
        write(tmp_path / "lib.html", "{% def card() %}OLD{% end %}")
        write(tmp_path / "page.html", "{% from 'lib.html' import card %}{{ card() }}")
        env = Environment(loader=FileSystemLoader(str(tmp_path)))
        assert env.get_template("page.html").render() == "OLD"
        time.sleep(0.01)
        write(tmp_path / "lib.html", "{% def card() %}NEW{% end %}")
        assert env.get_template("page.html").render() == "NEW"

    def test_edit_that_keeps_the_mtime_but_changes_the_size_is_picked_up(
        self, tmp_path: Path
    ) -> None:
        pinned = time.time_ns() - 10_000_000_000
        write(tmp_path / "p.html", "short", mtime_ns=pinned)
        env = Environment(loader=FileSystemLoader(str(tmp_path)))
        assert env.get_template("p.html").render() == "short"
        write(tmp_path / "p.html", "a much longer body", mtime_ns=pinned)
        assert env.get_template("p.html").render() == "a much longer body"


class TestShadowing:
    """A higher-priority search path gaining or losing a file changes what a name means."""

    def test_file_added_to_an_earlier_search_path_wins_on_next_load(self, tmp_path: Path) -> None:
        first, second = tmp_path / "first", tmp_path / "second"
        first.mkdir()
        write(second / "card.html", "{% def card() %}FROM-SECOND{% end %}")
        write(second / "page.html", "{% from 'card.html' import card %}{{ card() }}")
        env = Environment(loader=FileSystemLoader([str(first), str(second)]))
        assert env.get_template("page.html").render() == "FROM-SECOND"

        write(first / "card.html", "{% def card() %}FROM-FIRST{% end %}")
        assert env.get_template("page.html").render() == "FROM-FIRST"
        assert env.get_template("card.html").filename == str(first / "card.html")

        (first / "card.html").unlink()
        assert env.get_template("page.html").render() == "FROM-SECOND"
        assert env.get_template("card.html").filename == str(second / "card.html")

    def test_identical_shadow_copy_still_changes_the_resolved_file(self, tmp_path: Path) -> None:
        first, second = tmp_path / "first", tmp_path / "second"
        first.mkdir()
        body = "{% def card() %}SAME{% end %}"
        write(second / "card.html", body)
        env = Environment(loader=FileSystemLoader([str(first), str(second)]))
        assert env.get_template("card.html").filename == str(second / "card.html")
        write(first / "card.html", body)
        assert env.get_template("card.html").filename == str(first / "card.html")

    def test_choice_loader_follows_the_first_loader_that_has_the_name(self, tmp_path: Path) -> None:
        theme, base = tmp_path / "theme", tmp_path / "base"
        theme.mkdir()
        write(base / "card.html", "{% def card() %}BASE{% end %}")
        write(base / "page.html", "{% from 'card.html' import card %}{{ card() }}")
        env = Environment(
            loader=ChoiceLoader([FileSystemLoader(str(theme)), FileSystemLoader(str(base))])
        )
        assert env.get_template("page.html").render() == "BASE"
        write(theme / "card.html", "{% def card() %}THEME{% end %}")
        assert env.get_template("page.html").render() == "THEME"

    def test_resolve_filename_reports_the_winner_without_reading_it(self, tmp_path: Path) -> None:
        first, second = tmp_path / "first", tmp_path / "second"
        write(first / "x.html", "1")
        write(second / "x.html", "2")
        write(second / "only.html", "3")
        loader = FileSystemLoader([str(first), str(second)])
        assert loader.resolve_filename("x.html") == str(first / "x.html")
        assert loader.resolve_filename("only.html") == str(second / "only.html")
        assert loader.resolve_filename("missing.html") is None
        assert loader.resolve_filename("../outside.html") is None

    def test_dict_loader_change_is_still_detected(self) -> None:
        mapping = {"x.html": "one"}
        env = Environment(loader=DictLoader(mapping))
        assert env.get_template("x.html").render() == "one"
        mapping["x.html"] = "two"
        assert env.get_template("x.html").render() == "two"


class TestImportedSignatureStaleness:
    """Call-site warnings are recomputed when the component they call changes."""

    def test_warning_follows_the_imported_signature(self, tmp_path: Path) -> None:
        write(tmp_path / "lib.html", "{% def card(title) %}{{ title }}{% end %}")
        write(tmp_path / "page.html", "{% from 'lib.html' import card %}{{ card(title='x') }}")
        env = Environment(loader=FileSystemLoader(str(tmp_path)), validate_calls=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            assert env.get_template("page.html").warnings == []
            time.sleep(0.01)
            write(tmp_path / "lib.html", "{% def card(heading) %}{{ heading }}{% end %}")
            fresh = env.get_template("page.html")
        assert [w.code for w in fresh.warnings] == [ErrorCode.COMPONENT_CALL_SIGNATURE]
        assert "title" in fresh.warnings[0].message

    def test_circular_imports_do_not_loop_in_the_stale_check(self, tmp_path: Path) -> None:
        write(tmp_path / "a.html", "{% from 'b.html' import b %}{% def a() %}a{% end %}")
        write(tmp_path / "b.html", "{% from 'a.html' import a %}{% def b() %}b{% end %}")
        env = Environment(loader=FileSystemLoader(str(tmp_path)), validate_calls=True)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            env.get_template("a.html")
            env.get_template("a.html")
