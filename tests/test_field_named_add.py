"""Data fields whose names match built-in method names must render their value.

Regression: in the sandboxed environment (which Plume uses), {{ item.add }}
raised SecurityError even when item was a dict holding an "add" key, because
mutating method names were blocked by name before lookup. Separately, mappings
that are not dict subclasses (UserDict, ChainMap, MappingProxyType) resolved
attributes before keys, so {{ item.items }} printed the method.
"""

from __future__ import annotations

from collections import ChainMap, UserDict, namedtuple
from collections.abc import Callable
from dataclasses import dataclass
from types import MappingProxyType, SimpleNamespace

import pytest

from kida import Environment
from kida.sandbox import SandboxedEnvironment, SandboxPolicy, SecurityError

MUTATING_NAMES = [
    "add",
    "append",
    "extend",
    "insert",
    "pop",
    "remove",
    "sort",
    "reverse",
    "clear",
    "update",
    "discard",
]
MAPPING_METHOD_NAMES = ["items", "keys", "values", "get"]


@pytest.fixture(params=["plain", "lenient", "sandbox"])
def env(request: pytest.FixtureRequest) -> Environment:
    if request.param == "plain":
        return Environment()
    if request.param == "lenient":
        return Environment(strict_undefined=False)
    return SandboxedEnvironment()


@dataclass
class Record:
    add: str
    pop: str


Point = namedtuple("Point", ["add", "index"])


@pytest.mark.parametrize("name", MUTATING_NAMES + MAPPING_METHOD_NAMES + ["copy", "count", "index"])
@pytest.mark.parametrize(
    "source", ["{{ item.NAME }}", "{{ item?.NAME }}", "{{ item.NAME ?? 'fb' }}"]
)
def test_dict_key_named_like_method_renders(env: Environment, name: str, source: str) -> None:
    out = env.from_string(source.replace("NAME", name)).render(item={name: "VALUE"})
    assert out == "VALUE"


@pytest.mark.parametrize("name", MUTATING_NAMES)
@pytest.mark.parametrize(
    "make",
    [
        lambda n: UserDict({n: "VALUE"}),
        lambda n: ChainMap({n: "VALUE"}),
        lambda n: MappingProxyType({n: "VALUE"}),
        lambda n: SimpleNamespace(**{n: "VALUE"}),
    ],
    ids=["UserDict", "ChainMap", "MappingProxy", "SimpleNamespace"],
)
def test_mutating_name_on_other_containers_renders(
    env: Environment, name: str, make: Callable[[str], object]
) -> None:
    assert env.from_string("{{ item." + name + " }}").render(item=make(name)) == "VALUE"
    assert env.from_string("{{ item?." + name + " }}").render(item=make(name)) == "VALUE"


def test_dataclass_and_namedtuple_fields_named_add(env: Environment) -> None:
    assert env.from_string("{{ r.add }} {{ r.pop }}").render(r=Record("A", "P")) == "A P"
    assert env.from_string("{{ p.add }} {{ p.index }}").render(p=Point("A", "I")) == "A I"


def test_slots_field_named_add(env: Environment) -> None:
    class Slotted:
        __slots__ = ("add",)

        def __init__(self) -> None:
            self.add = "VALUE"

    assert env.from_string("{{ s.add }}").render(s=Slotted()) == "VALUE"


@pytest.mark.parametrize("name", [*MAPPING_METHOD_NAMES, "copy"])
@pytest.mark.parametrize(
    "make",
    [
        lambda n: UserDict({n: "VALUE"}),
        lambda n: ChainMap({n: "VALUE"}),
        lambda n: MappingProxyType({n: "VALUE"}),
    ],
    ids=["UserDict", "ChainMap", "MappingProxy"],
)
@pytest.mark.parametrize("source", ["{{ item.NAME }}", "{{ item?.NAME }}"])
def test_non_dict_mapping_key_wins_over_method(
    env: Environment, name: str, make: Callable[[str], object], source: str
) -> None:
    assert env.from_string(source.replace("NAME", name)).render(item=make(name)) == "VALUE"


def test_mapping_attribute_still_reachable_when_not_a_key(env: Environment) -> None:
    assert env.from_string("{{ item.data.present }}").render(item=UserDict({"present": "V"})) == "V"


def test_mapping_methods_still_callable_when_no_such_key(env: Environment) -> None:
    out = env.from_string("{{ item.keys() | list | join(',') }}").render(item=UserDict({"a": 1}))
    assert out == "a"


# --- The sandbox still blocks the real mutating methods -------------------------------


@pytest.mark.parametrize(
    ("source", "value"),
    [
        ("{{ items.append('new') }}", ["existing"]),
        ("{{ items.append }}", ["existing"]),
        ("{{ items.add(1) }}", {1}),
        ("{{ items.add }}", {1}),
        ("{{ items.pop() }}", ["existing"]),
        ("{{ items.update({'a': 1}) }}", {}),
        ("{{ items.clear() }}", {}),
        ("{{ items.remove('existing') }}", ["existing"]),
        ("{{ items.sort() }}", ["b", "a"]),
        ("{{ items.reverse() }}", ["b", "a"]),
        ("{{ items.extend(['x']) }}", ["a"]),
        ("{{ items.insert(0, 'x') }}", ["a"]),
        ("{{ items.discard(1) }}", {1}),
    ],
)
def test_sandbox_still_blocks_mutating_methods(source: str, value: object) -> None:
    before = value.copy()  # type: ignore[attr-defined]
    with pytest.raises(SecurityError):
        SandboxedEnvironment().from_string(source).render(items=value)
    assert value == before


def test_sandbox_blocks_mutating_method_reached_through_optional_access() -> None:
    items = ["existing"]
    with pytest.raises(SecurityError):
        SandboxedEnvironment().from_string("{{ items?.append }}").render(items=items)


def test_sandbox_blocks_user_defined_method_but_allows_class_data_attribute() -> None:
    class Bag:
        def __init__(self) -> None:
            self.log: list[str] = []

        def append(self, x: str) -> None:
            self.log.append(x)

    with pytest.raises(SecurityError):
        SandboxedEnvironment().from_string("{{ b.append('x') }}").render(b=Bag())

    class Data:
        append = "VALUE"

    assert SandboxedEnvironment().from_string("{{ d.append }}").render(d=Data()) == "VALUE"


def test_sandbox_still_blocks_mutating_name_on_dynamic_getattr_objects() -> None:
    class AnyAttr:
        def __getattr__(self, name: str) -> AnyAttr:
            return self

    with pytest.raises(SecurityError):
        SandboxedEnvironment().from_string("{{ x.add }}").render(x=AnyAttr())


def test_sandbox_mutating_opt_in_still_allows_methods() -> None:
    items = ["existing"]
    env = SandboxedEnvironment(sandbox_policy=SandboxPolicy(allow_mutating_methods=True))
    assert env.from_string("{{ items.append('new') }}").render(items=items) == "None"
    assert items == ["existing", "new"]


def test_sandbox_explicit_blocked_attribute_still_wins_over_data_key() -> None:
    env = SandboxedEnvironment(sandbox_policy=SandboxPolicy(blocked_attributes=frozenset({"add"})))
    with pytest.raises(SecurityError):
        env.from_string("{{ item.add }}").render(item={"add": "VALUE"})
