"""Structure reports must track the same revisions used for rendering."""

import pytest

from kida import DictLoader, Environment


@pytest.mark.parametrize("change", ["reload", "target", "all", "eviction"])
def test_structure_refreshes_after_ancestor_change(change):
    sources = {
        "child": '{% extends "layouts/main" %}{% block local %}child{% end %}',
        "layouts/main": '{% extends "./base" %}',
        "layouts/base": "{% block nav %}old {{ old }}{% end %}{% block gone %}X{% end %}",
        "other": "other",
    }
    env = Environment(
        loader=DictLoader(sources),
        auto_reload=change == "reload",
        cache_size=1 if change == "eviction" else 10,
    )
    first = env.get_template_structure("child")
    assert first and first.dependencies == {"old"}
    sources["layouts/base"] = "{% block nav %}new {{ new }}{% end %}{% block added %}Y{% end %}"
    if change == "target":
        assert env.get_template_structure("child") is first
        env.clear_template_cache(["layouts/base"])
    elif change == "all":
        env.clear_cache()
    elif change == "eviction":
        env.get_template("other")
    second = env.get_template_structure("child")
    assert second and set(second.block_names) == {"local", "nav", "added"}
    assert second.block_hashes["nav"] != first.block_hashes["nav"]
    assert second.block_hashes["local"] == first.block_hashes["local"]
    assert second.dependencies == {"new"}
    assert set(second.block_names) == set(env.get_template("child").list_blocks())


def test_structure_rechecks_missing_parent_and_leaf():
    sources = {"page": '{% extends "base" %}'}
    env = Environment(loader=DictLoader(sources))
    assert env.get_template_structure("page").block_names == ()
    sources["base"] = "{% block body %}ok{% end %}"
    assert env.get_template_structure("page").block_names == ("body",)
    del sources["base"]
    assert env.get_template_structure("page").block_names == ()
    sources["page"] = "{% block fresh %}new{% end %}"
    assert env.get_template_structure("page").block_names == ("fresh",)
    del sources["page"]
    assert env.get_template_structure("page") is None


def test_old_template_analysis_cannot_replace_current_structure():
    sources = {"page": "{% block before %}old{% end %}"}
    env = Environment(loader=DictLoader(sources))
    old = env.get_template("page")
    sources["page"] = "{% block after %}new{% end %}"
    current = env.get_template("page")
    assert set(old.template_metadata().blocks) == {"before"}
    assert env.get_template_structure("page").block_names == ("after",)
    assert set(current.template_metadata().blocks) == {"after"}
