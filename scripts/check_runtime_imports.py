"""Reject third-party imports that would put a runtime dependency on Kida.

The installed package keeps ``dependencies = []``. Production modules may
import the standard library and ``kida``. Optional framework adapters may
import Flask, Starlette, or Django only from inside a function under
``src/kida/contrib``. The optional ``wcwidth`` accelerator may be imported
only from inside a function and an ``ImportError`` handler.
"""

from __future__ import annotations

import ast
import sys
from importlib.util import resolve_name
from pathlib import Path
from typing import NoReturn

FRAMEWORKS = frozenset({"django", "flask", "starlette"})
ACCELERATORS = frozenset({"wcwidth"})
_STDLIB = sys.stdlib_module_names


def _literal_string(call: ast.Call, position: int, name: str) -> str | None:
    value = (
        call.args[position]
        if len(call.args) > position
        else next((keyword.value for keyword in call.keywords if keyword.arg == name), None)
    )
    return value.value if isinstance(value, ast.Constant) and isinstance(value.value, str) else None


def _is_import_module(func: ast.expr) -> bool:
    return (isinstance(func, ast.Name) and func.id == "import_module") or (
        isinstance(func, ast.Attribute) and func.attr == "import_module"
    )


def _mapping_strings(value: ast.expr) -> set[str] | None:
    if isinstance(value, ast.Dict):
        found: set[str] = set()
        for item in value.values:
            if not isinstance(item, ast.Constant) or not isinstance(item.value, str):
                return None
            found.add(item.value)
        return found
    if isinstance(value, ast.Call) and value.args:
        func = value.func
        called = (
            func.id
            if isinstance(func, ast.Name)
            else func.attr
            if isinstance(func, ast.Attribute)
            else ""
        )
        if called == "MappingProxyType":
            return _mapping_strings(value.args[0])
    return None


def _literal_maps(tree: ast.AST) -> dict[str, set[str]]:
    maps: dict[str, set[str]] = {}
    for node in ast.walk(tree):
        target: str | None = None
        value: ast.expr | None = None
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
        ):
            target = node.targets[0].id
            value = node.value
        elif (
            isinstance(node, ast.AnnAssign)
            and isinstance(node.target, ast.Name)
            and node.value is not None
        ):
            target = node.target.id
            value = node.value
        if (
            target is not None
            and value is not None
            and (strings := _mapping_strings(value)) is not None
        ):
            maps[target] = strings
    return maps


def _parents(tree: ast.AST) -> dict[ast.AST, ast.AST]:
    parents: dict[ast.AST, ast.AST] = {}
    for parent in ast.walk(tree):
        for child in ast.iter_child_nodes(parent):
            parents[child] = parent
    return parents


def _catches_import_error(node: ast.Try) -> bool:
    for handler in node.handlers:
        typ = handler.type
        if typ is None:
            continue
        names = typ.elts if isinstance(typ, ast.Tuple) else (typ,)
        if any(
            (isinstance(name, ast.Name) and name.id == "ImportError")
            or (isinstance(name, ast.Attribute) and name.attr == "ImportError")
            for name in names
        ):
            return True
    return False


def _inside_import_error_handler(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current: ast.AST | None = node
    while current is not None and current in parents:
        parent = parents[current]
        if isinstance(parent, ast.Try) and current in parent.body and _catches_import_error(parent):
            return True
        current = parent
    return False


def _inside_function(node: ast.AST, parents: dict[ast.AST, ast.AST]) -> bool:
    current: ast.AST | None = node
    while current is not None and current in parents:
        current = parents[current]
        if isinstance(current, ast.FunctionDef | ast.AsyncFunctionDef):
            return True
    return False


def _resolve_literal(name: str, package: str | None) -> str | None:
    if not name.startswith("."):
        return name
    if package is None:
        return None
    try:
        return resolve_name(name, package)
    except ImportError:
        return None


def _call_targets(call: ast.Call, maps: dict[str, set[str]]) -> list[str] | str:
    """Return literal module names, or an error when a dynamic import is unproven."""
    name = _literal_string(call, 0, "name")
    if name is not None:
        package = _literal_string(call, 1, "package")
        resolved = _resolve_literal(name, package)
        if resolved is None and name.startswith("."):
            return []
        if resolved is None:
            return "dynamic import could not be proven to stay in the standard library or kida"
        return [resolved]
    arg = (
        call.args[0]
        if call.args
        else next((keyword.value for keyword in call.keywords if keyword.arg == "name"), None)
    )
    if isinstance(arg, ast.Subscript) and isinstance(arg.value, ast.Name):
        values = maps.get(arg.value.id)
        if values is not None:
            return sorted(values)
    return "dynamic import could not be proven to stay in the standard library or kida"


def _top_level(name: str) -> str:
    return name.split(".", 1)[0]


def _violation(
    name: str,
    *,
    filename: str,
    function_local: bool,
    guarded: bool,
) -> str | None:
    top = _top_level(name)
    if top in _STDLIB or top == "kida" or name.startswith("."):
        return None
    if top in ACCELERATORS:
        if function_local and guarded:
            return None
        return (
            f"optional accelerator import {name!r} must stay inside a function "
            "and an ImportError handler"
        )
    if top in FRAMEWORKS:
        if function_local and "/contrib/" in f"/{filename}":
            return None
        return (
            f"optional framework import {name!r} must stay inside a function under src/kida/contrib"
        )
    return (
        f"third-party import {name!r}. The installed package keeps dependencies = []. "
        "Use the standard library or kida, and keep optional integrations behind their documented guards."
    )


def _imports(tree: ast.AST, parents: dict[ast.AST, ast.AST], maps: dict[str, set[str]]):
    for node in ast.walk(tree):
        context = (
            _inside_function(node, parents),
            _inside_import_error_handler(node, parents),
        )
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield node.lineno, alias.name, context
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and isinstance(node.module, str):
            for alias in node.names:
                yield node.lineno, f"{node.module}.{alias.name}", context
        elif isinstance(node, ast.ImportFrom) and node.level:
            continue
        elif isinstance(node, ast.Call) and _is_import_module(node.func):
            found = _call_targets(node, maps)
            if isinstance(found, str):
                yield node.lineno, found, context
            else:
                for name in found:
                    yield node.lineno, name, context


def _raise_walk_error(error: OSError) -> NoReturn:
    raise error


def main(argv: list[str] | None = None) -> int:
    parser_args = _parser().parse_args(argv)
    source: Path = parser_args.source
    if not source.is_dir():
        print(f"{source.as_posix()}: source directory missing or not a directory.", file=sys.stderr)
        return 2
    try:
        paths = sorted(
            folder / name
            for folder, _, names in source.walk(on_error=_raise_walk_error)
            for name in names
            if name.endswith(".py")
        )
    except OSError as error:
        print(f"{source.as_posix()}: could not list Python sources: {error}", file=sys.stderr)
        return 2
    if not paths:
        print(f"{source.as_posix()}: no Python source files found.", file=sys.stderr)
        return 2

    status = 0
    for path in paths:
        filename = path.as_posix()
        try:
            tree = ast.parse(path.read_bytes(), filename=filename)
        except OSError as error:
            print(f"{filename}: could not read Python source: {error.strerror}", file=sys.stderr)
            return 2
        except SyntaxError as error:
            print(
                f"{filename}:{error.lineno}: could not parse Python source: {error.msg}",
                file=sys.stderr,
            )
            return 2
        parents = _parents(tree)
        maps = _literal_maps(tree)
        for line, name, (function_local, guarded) in sorted(
            _imports(tree, parents, maps), key=lambda item: (item[0], item[1])
        ):
            if name.startswith("dynamic import"):
                print(f"{filename}:{line}: {name}.", file=sys.stderr)
                status = 1
                continue
            if error := _violation(
                name, filename=filename, function_local=function_local, guarded=guarded
            ):
                print(f"{filename}:{line}: {error}", file=sys.stderr)
                status = 1
    if status == 0:
        print(f"Checked {len(paths)} Python files for runtime import violations.")
    return status


def _parser():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("src/kida"))
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
