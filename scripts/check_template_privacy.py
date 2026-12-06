"""Fail when code outside the template package touches Template's private fields.

``kida.template`` owns ``Template``. A private attribute read or write in any
other module is internal reach. Names that only Template stores, such as
``_optimized_ast``, are flagged on any receiver. Names that other classes also
store, such as ``_source`` and ``_filename``, are flagged when the receiver
looks like a template (``template``, ``tpl``, ``included``, or a name
containing ``template``). ``getattr``, ``hasattr``, ``setattr``, and
``delattr`` with a literal private name follow the same rule. A non-literal
attribute name on a template-shaped receiver is ``Template.<dynamic>``.

Existing sites are listed in ``scripts/template_privacy_baseline.json``. A new
site fails. A site that disappears fails until the baseline drops it.

The supported reads are ``Template.source``, ``Template.optimized_ast``,
``Template.filename``, and ``Template.environment``.
"""

from __future__ import annotations

import ast
import json
import sys
from collections import Counter
from pathlib import Path

DEFAULT_SOURCE = Path("src/kida")
DEFAULT_BASELINE = Path("scripts/template_privacy_baseline.json")
SCHEMA = 1
_OWNER_CLASSES = frozenset(
    {
        "Template",
        "TemplateInheritanceMixin",
        "TemplateIntrospectionMixin",
    }
)
_DYNAMIC_CALLS = frozenset({"getattr", "hasattr", "setattr", "delattr"})
_EXACT_RECEIVERS = frozenset({"tpl", "tmpl", "included", "imported"})


def _private(name: str) -> bool:
    return name.startswith("_") and not (name.startswith("__") and name.endswith("__"))


def _display(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _repo_root(source: Path) -> Path:
    if source.name == "kida" and source.parent.name == "src":
        return source.parent.parent
    return source


def _in_template_package(source: Path, path: Path) -> bool:
    relative = path.relative_to(source)
    return bool(relative.parts) and relative.parts[0] == "template"


def _slot_names(value: ast.expr | None) -> set[str]:
    if not isinstance(value, (ast.Tuple, ast.List, ast.Set)):
        return set()
    return {
        element.value
        for element in value.elts
        if isinstance(element, ast.Constant)
        and isinstance(element.value, str)
        and _private(element.value)
    }


def _class_private_attrs(node: ast.ClassDef) -> set[str]:
    found: set[str] = set()
    for child in node.body:
        target = None
        value = None
        if isinstance(child, ast.Assign) and len(child.targets) == 1:
            target = child.targets[0]
            value = child.value
        elif isinstance(child, ast.AnnAssign):
            target = child.target
            value = child.value
        if isinstance(target, ast.Name) and target.id == "__slots__":
            found.update(_slot_names(value))
    for sub in ast.walk(node):
        if (
            isinstance(sub, ast.Attribute)
            and isinstance(sub.ctx, ast.Store)
            and isinstance(sub.value, ast.Name)
            and sub.value.id == "self"
            and _private(sub.attr)
        ):
            found.add(sub.attr)
    return found


def _parsed(source: Path) -> list[tuple[Path, ast.AST]]:
    parsed: list[tuple[Path, ast.AST]] = []
    for path in sorted(source.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        parsed.append((path, ast.parse(path.read_bytes(), filename=str(path))))
    return parsed


def classify(source: Path) -> tuple[set[str], set[str]]:
    """Return Template's private names, and the subset no other class stores."""
    owned: set[str] = set()
    shared: set[str] = set()
    for path, tree in _parsed(source):
        owner_file = _in_template_package(source, path)
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            attrs = _class_private_attrs(node)
            if owner_file and node.name in _OWNER_CLASSES:
                owned.update(attrs)
            else:
                shared.update(attrs)
    return owned, owned - shared


def _receiver_name(expr: ast.expr) -> str | None:
    if isinstance(expr, ast.Name):
        return expr.id
    if isinstance(expr, ast.Attribute):
        return expr.attr
    if isinstance(expr, ast.Call):
        func = expr.func
        if isinstance(func, ast.Name):
            return func.id
        if isinstance(func, ast.Attribute):
            return func.attr
    if isinstance(expr, ast.Subscript):
        return _receiver_name(expr.value)
    return None


def _template_receiver(name: str | None) -> bool:
    if name is None:
        return False
    lowered = name.lower()
    return lowered in _EXACT_RECEIVERS or "template" in lowered


def _dynamic_access(node: ast.Call) -> tuple[str | None, str | None] | None:
    func = node.func
    if not isinstance(func, ast.Name) or func.id not in _DYNAMIC_CALLS:
        return None
    if len(node.args) < 2:
        return None
    receiver = _receiver_name(node.args[0])
    attr = node.args[1]
    if isinstance(attr, ast.Constant):
        if not isinstance(attr.value, str) or not _private(attr.value):
            return None
        return attr.value, receiver
    return None, receiver


def _symbol(
    attr: str | None,
    receiver: str | None,
    private: set[str],
    distinctive: set[str],
) -> str | None:
    if attr is None:
        if _template_receiver(receiver):
            return "Template.<dynamic>"
        return None
    if attr not in private:
        return None
    if attr in distinctive or _template_receiver(receiver):
        return f"Template.{attr}"
    return None


def scan(source: Path) -> tuple[Counter[tuple[str, str]], dict[tuple[str, str], int]]:
    root = _repo_root(source)
    private, distinctive = classify(source)
    counts: Counter[tuple[str, str]] = Counter()
    lines: dict[tuple[str, str], int] = {}
    for path, tree in _parsed(source):
        if _in_template_package(source, path):
            continue
        display = _display(path, root)
        for line, attr, receiver in _accesses(tree):
            symbol = _symbol(attr, receiver, private, distinctive)
            if symbol is None:
                continue
            key = (display, symbol)
            counts[key] += 1
            lines.setdefault(key, line)
    return counts, lines


def _accesses(tree: ast.AST) -> list[tuple[int, str | None, str | None]]:
    found: list[tuple[int, str | None, str | None]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and _private(node.attr):
            found.append((node.lineno, node.attr, _receiver_name(node.value)))
        elif isinstance(node, ast.Call):
            dynamic = _dynamic_access(node)
            if dynamic is not None:
                attr, receiver = dynamic
                found.append((node.lineno, attr, receiver))
    return found


def _load_baseline(path: Path) -> Counter[tuple[str, str]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        raise ValueError(f"{path.as_posix()}: could not read baseline: {error}") from error
    if payload.get("schema") != SCHEMA or not isinstance(payload.get("findings"), list):
        raise ValueError(f"{path.as_posix()}: expected schema {SCHEMA} and a findings list.")
    counts: Counter[tuple[str, str]] = Counter()
    for row in payload["findings"]:
        if not isinstance(row, dict):
            raise ValueError(f"{path.as_posix()}: each finding must be an object.")
        file = row.get("path")
        symbol = row.get("symbol")
        count = row.get("count")
        if not isinstance(file, str) or not isinstance(symbol, str) or type(count) is not int:
            raise ValueError(f"{path.as_posix()}: findings need path, symbol, and integer count.")
        if count < 1:
            raise ValueError(f"{path.as_posix()}: {file} {symbol}: count must be positive.")
        key = (file, symbol)
        if key in counts:
            raise ValueError(f"{path.as_posix()}: duplicate finding {file} {symbol}.")
        counts[key] = count
    return counts


def _write_baseline(path: Path, counts: Counter[tuple[str, str]]) -> None:
    payload = {
        "schema": SCHEMA,
        "findings": [
            {"path": file, "symbol": symbol, "count": counts[(file, symbol)]}
            for file, symbol in sorted(counts)
        ],
    }
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def compare(
    found: Counter[tuple[str, str]],
    allowed: Counter[tuple[str, str]],
    lines: dict[tuple[str, str], int],
) -> list[str]:
    errors: list[str] = []
    for key in sorted(set(found) | set(allowed)):
        file, symbol = key
        actual = found[key]
        expected = allowed[key]
        if actual > expected:
            where = f"{file}:{lines.get(key, 1)}"
            errors.append(
                f"{where}: new private Template attribute {symbol!r} "
                f"({actual}, baseline allows {expected}). "
                "Use Template.source, Template.optimized_ast, Template.filename, "
                "or Template.environment. Update "
                "scripts/template_privacy_baseline.json only for a mutation "
                "that already shipped."
            )
        elif actual < expected:
            errors.append(
                f"{file}: baselined private Template attribute {symbol!r} is gone "
                f"(baseline {expected}, found {actual}). "
                "Remove it from scripts/template_privacy_baseline.json."
            )
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    source: Path = args.source
    baseline: Path = args.baseline
    if not source.is_dir():
        print(f"{source.as_posix()}: source directory missing or not a directory.", file=sys.stderr)
        return 2
    try:
        next(source.rglob("*.py"))
    except StopIteration:
        print(f"{source.as_posix()}: no Python source files found.", file=sys.stderr)
        return 2
    except OSError as error:
        print(f"{source.as_posix()}: could not list Python sources: {error}", file=sys.stderr)
        return 2
    try:
        found, lines = scan(source)
    except SyntaxError as error:
        print(
            f"{error.filename}:{error.lineno}: could not parse Python source: {error.msg}",
            file=sys.stderr,
        )
        return 2
    if args.write:
        _write_baseline(baseline, found)
        print(f"Wrote {len(found)} private Template attribute sites to {baseline.as_posix()}.")
        return 0
    try:
        allowed = _load_baseline(baseline)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    errors = compare(found, allowed, lines)
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print(f"Checked {sum(found.values())} baselined private Template attribute accesses.")
    return 0


def _parser():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_SOURCE)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument(
        "--write",
        action="store_true",
        help="Replace the baseline with the Template attribute accesses found in --source.",
    )
    return parser


if __name__ == "__main__":
    raise SystemExit(main())
