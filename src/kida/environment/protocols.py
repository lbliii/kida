"""Contracts for Kida loaders, filters, and tests.

``Loader``, ``Filter``, and ``Test`` are ``@runtime_checkable`` protocols.
``isinstance`` checks that the expected attributes are present. It does not
check signatures, return values, or whether a method is synchronous.

Registration checks the call shape Kida actually uses, and only at
registration time:

- ``Environment(loader=...)`` and ``env.loader = ...`` call
  :func:`validate_loader`.
- ``add_filter``, ``update_filters``, ``env.filters[name] = ...``,
  ``env.filters.update``, ``@env.filter``, and extension ``get_filters``
  call :func:`validate_filter`.
- The same paths for tests call :func:`validate_test`.
- :class:`~kida.environment.loaders.FunctionLoader` calls
  :func:`validate_load_func` on the wrapped callable.

Rendering does not repeat these checks. Writes to the private ``_filters``
and ``_tests`` dicts are not registration and are not checked.

A signature that :func:`inspect.signature` cannot read is accepted. Builtin
types such as ``int`` and some extension callables have no Python signature;
rejecting them would break working registrations. Return annotations are not
checked: tests only need to be truthy, and loader return values are checked
when a template is loaded.
"""

from __future__ import annotations

import inspect
from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from collections.abc import Callable

_POSITIONAL = (
    inspect.Parameter.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD,
    inspect.Parameter.VAR_POSITIONAL,
)


@runtime_checkable
class Loader(Protocol):
    """Template source provider.

    Kida calls ``get_source(name)`` with one positional argument and expects
    ``(source, filename)``. It calls ``list_templates()`` with no arguments
    when a loader must be enumerated (``ChoiceLoader``, ``PrefixLoader``, and
    tooling). ``list_templates`` may return an empty list when the source
    cannot be listed.
    """

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Load template source.

        Args:
            name: Template identifier

        Returns:
            Tuple of (source_code, optional_filename)

        Raises:
            TemplateNotFoundError: If template doesn't exist
        """
        ...

    def list_templates(self) -> list[str]:
        """List all available templates."""
        ...


@runtime_checkable
class Filter(Protocol):
    """Template filter.

    Kida calls ``func(value, *args, **kwargs)``. The piped value is always
    the first positional argument. Further positional and keyword arguments
    come from the template call. A second required parameter is valid
    (``{{ value | name(arg) }}``).
    """

    def __call__(self, value: Any, *args: Any, **kwargs: Any) -> Any:
        """Apply filter to value."""
        ...


@runtime_checkable
class Test(Protocol):
    """Template test.

    Kida calls ``func(value, *args, **kwargs)`` from ``{% if value is name %}``.
    The result is used as a boolean. The return annotation is not enforced.
    """

    def __call__(self, value: Any, *args: Any, **kwargs: Any) -> bool:
        """Test value, return True/False."""
        ...


def validate_loader(loader: object) -> None:
    """Raise ``TypeError`` when ``loader`` cannot answer Kida's loader calls.

    ``None`` is not valid here. ``Environment`` allows ``loader=None`` before
    calling this function.
    """
    if isinstance(loader, type):
        qualname = loader.__qualname__
        raise TypeError(
            f"Cannot use {qualname} as a loader: pass an instance, not the class. "
            f"Example: {qualname}(...). "
            "Kida calls loader.get_source(name) and loader.list_templates()."
        )

    type_name = type(loader).__qualname__
    missing: list[str] = []
    uncallable: list[str] = []
    methods: dict[str, Callable[..., Any]] = {}
    for method_name in ("get_source", "list_templates"):
        try:
            attr = getattr(loader, method_name)
        except AttributeError:
            missing.append(method_name)
            continue
        if not callable(attr):
            uncallable.append(f"{method_name} ({type(attr).__name__})")
            continue
        methods[method_name] = attr

    if missing or uncallable:
        parts: list[str] = []
        if missing:
            parts.append("missing callable " + ", ".join(f"{name}()" for name in missing))
        if uncallable:
            parts.append("not callable: " + ", ".join(uncallable))
        detail = "; ".join(parts)
        raise TypeError(
            f"Cannot use {type_name} as a loader: {detail}. "
            "Kida calls loader.get_source(name) and loader.list_templates(). "
            "Implement both methods, or wrap a one-argument function with FunctionLoader. "
            "list_templates() may return [] when the source cannot be enumerated."
        )

    _require_call_shape(
        methods["get_source"],
        count=1,
        call="get_source(name)",
        prefix=f"Cannot use {type_name} as a loader",
    )
    _require_call_shape(
        methods["list_templates"],
        count=0,
        call="list_templates()",
        prefix=f"Cannot use {type_name} as a loader",
        extra=(
            "Give extra parameters defaults, or return [] when the loader "
            "cannot enumerate templates."
        ),
    )


def validate_filter(name: str, func: object, *, owner: str | None = None) -> None:
    """Raise ``TypeError`` when ``func`` cannot be called as a filter."""
    _validate_callable_hook(name, func, kind="filter", owner=owner)


def validate_test(name: str, func: object, *, owner: str | None = None) -> None:
    """Raise ``TypeError`` when ``func`` cannot be called as a test."""
    _validate_callable_hook(name, func, kind="test", owner=owner)


def validate_load_func(load_func: object) -> None:
    """Raise ``TypeError`` when a ``FunctionLoader`` callable cannot take a name."""
    if not callable(load_func):
        raise TypeError(
            "FunctionLoader load function must be callable and accept the template name. "
            f"Got {type(load_func).__name__}. Kida calls load_func(name)."
        )
    signature = _signature(load_func)
    if signature is None or _binds(signature, 1):
        return
    raise TypeError(
        "FunctionLoader load function "
        f"{_subject(load_func)}{signature} cannot be called as load_func(name). "
        "Kida calls load_func(name) and expects a string, a (source, filename) tuple, or None."
    )


def _validate_callable_hook(name: str, func: object, *, kind: str, owner: str | None) -> None:
    label = _registration_label(kind, name, owner)
    call = f"Kida calls {kind}s as func(value, *args, **kwargs)."
    if not callable(func):
        raise TypeError(
            f"Cannot register {label}: expected a callable, got {type(func).__name__}. {call}"
        )
    signature = _signature(func)
    if signature is None or _has_positional_slot(signature):
        return
    raise TypeError(
        f"Cannot register {label}: {_subject(func)}{signature} cannot accept the piped "
        f"value as a positional argument. {call} "
        f"Give the value a positional parameter: def {name}(value, ...)."
    )


def _registration_label(kind: str, name: str, owner: str | None) -> str:
    registered = f"{kind} {name!r}"
    if owner is None:
        return registered
    return f"{registered} from {owner}"


def _subject(func: object) -> str:
    qualname = getattr(func, "__qualname__", None)
    if isinstance(qualname, str):
        return qualname
    plain_name = getattr(func, "__name__", None)
    if isinstance(plain_name, str):
        return plain_name
    return type(func).__qualname__


def _signature(func: Callable[..., Any]) -> inspect.Signature | None:
    try:
        return inspect.signature(func)
    except TypeError, ValueError:
        return None


def _has_positional_slot(signature: inspect.Signature) -> bool:
    for param in signature.parameters.values():
        if param.kind in _POSITIONAL:
            return True
        if param.kind is inspect.Parameter.KEYWORD_ONLY:
            return False
    return False


def _binds(signature: inspect.Signature, count: int) -> bool:
    try:
        signature.bind(*([None] * count))
    except TypeError:
        return False
    return True


def _require_call_shape(
    method: Callable[..., Any],
    *,
    count: int,
    call: str,
    prefix: str,
    extra: str | None = None,
) -> None:
    signature = _signature(method)
    if signature is None or _binds(signature, count):
        return
    hint = f" {extra}" if extra else ""
    raise TypeError(
        f"{prefix}: {_subject(method)}{signature} cannot be called as {call}. "
        f"Kida calls loader.get_source(name) and loader.list_templates().{hint}"
    )
