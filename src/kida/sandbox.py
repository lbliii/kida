"""Sandboxed template execution — defense-in-depth for risky templates.

``SandboxedEnvironment`` restricts attribute access, callable types, range
sizes, and imports to reduce the blast radius of a template that attempts to
reach out of its intended context. It is **not** an isolation boundary: it
does not restrict CPU, memory, or wall-clock use; it does not sandbox objects
you place in the render context; and the Python object model is large enough
that novel escapes are possible.

**Never render fully untrusted template source against a production context
with this sandbox alone.** Combine it with OS-level isolation (process
boundary, container, seccomp, WASM, etc.), a curated render context of
primitive types, and a wall-clock timeout. See ``SECURITY.md`` for the full
threat model and hardening guidance.

Usage::

    from kida import SandboxedEnvironment

    env = SandboxedEnvironment()
    # Templates cannot access __dunder__ attributes, call unsafe functions,
    # or import modules.
    env.from_string("{{ user.name }}").render(user=user)  # OK
    env.from_string("{{ user.__class__ }}").render(user=user)  # blocked

Custom policy::

    from kida.sandbox import SandboxPolicy, SandboxedEnvironment

    policy = SandboxPolicy(
        allowed_attributes={"name", "title", "items", "keys", "values"},
        blocked_types={type, type(lambda: 0)},
    )
    env = SandboxedEnvironment(sandbox_policy=policy)

"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, cast, final

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable

from kida.environment.core import Environment
from kida.exceptions import ErrorCode, TemplateError
from kida.utils.safe_ops import SANDBOX_MAX_INT_BITS, SANDBOX_MAX_SEQUENCE_SIZE, range_length

# Types that are never safe to expose in templates
_FUNCTION_TYPE = type(lambda: 0)
_DEFAULT_SANDBOX_MARKER = object()
_UNSAFE_TYPES = frozenset(
    {
        type,  # type() can access metaclasses
        _FUNCTION_TYPE,  # function type — can access __globals__
        type((lambda: 0).__code__),  # code objects
        type(type.__dict__["__dict__"]),  # getset_descriptor
    }
)


def _no_trusted_callables() -> tuple[object, ...]:
    """Return the empty trusted-callable set for direct helper use."""
    return ()


# Attribute names that are always blocked
_BLOCKED_ATTRS = frozenset(
    {
        "__class__",
        "__subclasses__",
        "__bases__",
        "__mro__",
        "__dict__",
        "__globals__",
        "__code__",
        "__func__",
        "__self__",
        "__module__",
        "__init__",
        "__new__",
        "__del__",
        "__init_subclass__",
        "__set_name__",
        "__reduce__",
        "__reduce_ex__",
        "__getattr__",
        "__setattr__",
        "__delattr__",
        "__getattribute__",
        "__import__",
        "__loader__",
        "__spec__",
        "__builtins__",
        # Descriptor protocol
        "__get__",
        "__set__",
        "__delete__",
        # Frame/traceback access
        "gi_frame",
        "gi_code",
        "cr_frame",
        "cr_code",
        "ag_frame",
        "ag_code",
        "f_locals",
        "f_globals",
        "f_code",
        "f_builtins",
        "tb_frame",
        "tb_next",
        # OS-level
        "func_globals",
        "func_code",
    }
)

# Read-only method names safe on common collection/string types.
# Mutating methods (append, pop, clear, etc.) are excluded by default to
# prevent untrusted templates from modifying application state.
_SAFE_COLLECTION_METHODS = frozenset(
    {
        # dict read-only
        "items",
        "keys",
        "values",
        "get",
        "copy",
        # sequence read-only
        "count",
        "index",
        # set read-only
        "union",
        "intersection",
        "difference",
        "issubset",
        "issuperset",
        "symmetric_difference",
        # string methods (all non-mutating)
        "startswith",
        "endswith",
        "strip",
        "lstrip",
        "rstrip",
        "split",
        "rsplit",
        "join",
        "replace",
        "lower",
        "upper",
        "title",
        "capitalize",
        "format",
        "encode",
        "decode",
        "find",
        "rfind",
        "removeprefix",
        "removesuffix",
    }
)

# Mutating methods that are allowed only when the policy opts in.
_MUTATING_COLLECTION_METHODS = frozenset(
    {
        "append",
        "extend",
        "insert",
        "pop",
        "remove",
        "sort",
        "reverse",
        "clear",
        "update",
        "add",
        "discard",
    }
)


@final
@dataclass(frozen=True)
class SandboxPolicy:
    """Configuration for sandbox restrictions.

    Attributes:
        allowed_attributes: If set, only these attribute names are accessible
            (plus safe collection methods). If None, all non-blocked attributes
            are allowed.
        blocked_attributes: Additional attribute names to block (merged with
            the built-in blocked set).
        blocked_types: Object types that cannot be accessed at all.
            Default blocks function, type, and code objects.
        allow_import: Whether ``__import__`` is available. Default: False.
        allow_mutating_methods: Whether mutating collection methods (append,
            pop, clear, etc.) are accessible. Default: False.
        allow_calling: Set of type names whose instances may be called.
            If None (default), non-blocked callable types are allowed. Python
            functions are callable only when registered as environment globals
            or compiled by Kida. Pass an empty frozenset to block all calls.
        max_output_size: Maximum render output length in characters.
            None means unlimited.
        max_range: Maximum range() size. Default: 10000.
    """

    allowed_attributes: frozenset[str] | None = None
    blocked_attributes: frozenset[str] = frozenset()
    blocked_types: frozenset[type] = frozenset()
    allow_import: bool = False
    allow_mutating_methods: bool = False
    allow_calling: frozenset[str] | None = None
    max_output_size: int | None = None
    max_range: int = 10000


DEFAULT_POLICY = SandboxPolicy()


class SecurityError(TemplateError):
    """Raised when a sandbox policy violation is detected.

    Includes an error code and actionable suggestion for resolving the
    violation. All security errors inherit from TemplateError, so they
    are caught by ``except TemplateError``.

    Example::

        SecurityError: Access to attribute '__class__' is blocked by sandbox policy
          Hint: Remove the attribute access, or add '__class__' to
                SandboxPolicy(allowed_attributes=...) if you trust this template.
          Docs: https://lbliii.github.io/kida/docs/errors/#k-sec-001
    """

    def __init__(
        self,
        message: str,
        *,
        code: ErrorCode | None = None,
        suggestion: str | None = None,
    ):
        self.message = message
        self.code = code
        self.suggestion = suggestion
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        parts = [self.message]
        if self.suggestion:
            parts.append(f"  Hint: {self.suggestion}")
        if self.code:
            parts.append(f"  Docs: {self.code.docs_url}")
        return "\n".join(parts)


def _is_attr_blocked(name: str, policy: SandboxPolicy) -> bool:
    """Check if an attribute name is blocked by the policy."""
    if name in _BLOCKED_ATTRS or name in policy.blocked_attributes:
        return True
    # Block all dunder access except __len__, __iter__, __contains__, __getitem__
    if name.startswith("__") and name.endswith("__"):
        return name not in {
            "__len__",
            "__iter__",
            "__contains__",
            "__getitem__",
            "__str__",
            "__repr__",
        }
    # Check mutating methods — blocked unless policy opts in
    if name in _MUTATING_COLLECTION_METHODS:
        return not policy.allow_mutating_methods
    if policy.allowed_attributes is not None:
        return name not in policy.allowed_attributes and name not in _SAFE_COLLECTION_METHODS
    return False


def _is_stored_data_attribute(obj: object, name: str) -> bool:
    """Return True when ``name`` is plain data held by ``obj`` itself.

    Used by the sandbox so a data field named like a mutating method
    (``add``, ``pop``, ``append``...) can be read. The name counts as data when:

    - ``obj`` is a Mapping and holds ``name`` as a key, or
    - ``name`` is set in the instance ``__dict__`` or in a slot, or
    - the class defines ``name`` as a non-callable, non-classmethod attribute
      (a plain class attribute, a property, or a namedtuple field).

    Names supplied only by ``__getattr__``, and real methods, are not data.
    """
    if isinstance(obj, Mapping):
        try:
            if name in obj:
                return True
        except Exception:  # a hostile __contains__ does not make it data
            return False
    try:
        instance_dict = object.__getattribute__(obj, "__dict__")
    except AttributeError:
        instance_dict = None
    if isinstance(instance_dict, dict) and name in instance_dict:
        return True
    for cls in type(obj).__mro__:
        slots = vars(cls).get("__slots__", ())
        if isinstance(slots, str):
            slots = (slots,)
        if name in slots:
            try:
                object.__getattribute__(obj, name)
            except AttributeError:
                return False
            return True
    for cls in type(obj).__mro__:
        if name in vars(cls):
            raw = vars(cls)[name]
            if isinstance(raw, classmethod):
                return False
            return not callable(raw)
    return False


def _blocked_unless_data(obj: object, name: str, policy: SandboxPolicy) -> bool:
    """Sandbox name check that lets a mutating-method name through for data.

    Explicit blocks (``blocked_attributes``, dunders) and allowlist misses still
    win. Only the default mutating-method block is relaxed, and only when the
    name resolves to stored data rather than to a method.
    """
    if not _is_attr_blocked(name, policy):
        return False
    if name not in _MUTATING_COLLECTION_METHODS or policy.allow_mutating_methods:
        return True
    if name in _BLOCKED_ATTRS or name in policy.blocked_attributes:
        return True
    if policy.allowed_attributes is not None and (
        name not in policy.allowed_attributes and name not in _SAFE_COLLECTION_METHODS
    ):
        return True
    return not _is_stored_data_attribute(obj, name)


def _is_type_blocked(obj: object, policy: SandboxPolicy) -> bool:
    """Check if an object's type is blocked."""
    obj_type = type(obj)
    return obj_type in _UNSAFE_TYPES or obj_type in policy.blocked_types


def _make_sandboxed_getattr(policy: SandboxPolicy, *, strict: bool = False):
    """Create a sandboxed version of safe_getattr."""
    from kida.template.helpers import MISSING, UNDEFINED

    def missing(obj: object, name: str) -> object:
        if not strict:
            return UNDEFINED
        from itertools import islice

        from kida.exceptions import UndefinedError
        from kida.render_context import get_render_context

        # Suggest only permitted field names on plain records. Avoid inspecting
        # arbitrary objects or enumerating unbounded data in the error path.
        names = (
            frozenset(
                key
                for key in islice(obj, 128)
                if type(key) is str and not _is_attr_blocked(key, policy)
            )
            if type(obj) is dict
            else frozenset()
        )
        ctx = get_render_context()
        raise UndefinedError(
            name,
            ctx.template_name if ctx else None,
            ctx.line if ctx else None,
            available_names=names,
            kind="attribute/key",
        ) from None

    def sandboxed_getattr(obj: object, name: str) -> object:
        if obj is None:
            if _is_attr_blocked(name, policy):
                raise SecurityError(
                    f"Access to attribute {name!r} is blocked by sandbox policy",
                    code=ErrorCode.BLOCKED_ATTRIBUTE,
                    suggestion=f"Remove the attribute access, or add {name!r} to "
                    "SandboxPolicy(allowed_attributes=...) if you trust this template.",
                )
            return missing(obj, name)
        if _blocked_unless_data(obj, name, policy):
            raise SecurityError(
                f"Access to attribute {name!r} is blocked by sandbox policy",
                code=ErrorCode.BLOCKED_ATTRIBUTE,
                suggestion=f"Remove the attribute access, or add {name!r} to "
                "SandboxPolicy(allowed_attributes=...) if you trust this template.",
            )
        if _is_type_blocked(obj, policy):
            raise SecurityError(
                f"Access to objects of type {type(obj).__name__!r} is blocked by sandbox policy",
                code=ErrorCode.BLOCKED_TYPE,
                suggestion=f"Remove {type(obj).__name__!r} from SandboxPolicy(blocked_types=...) "
                "if you trust this template, or avoid passing objects of this type to the template.",
            )
        # Delegate to standard resolution, but with checks
        if type(obj) is dict:
            d = cast("dict[str, Any]", obj)
            val = d.get(name, MISSING)
            if val is not MISSING:
                return "" if val is None else val
            val = getattr(obj, name, MISSING)
            if val is not MISSING:
                return "" if val is None else val
            return missing(obj, name)
        if isinstance(obj, dict):
            d = cast("dict[str, Any]", obj)
            try:
                val = d[name]
                return "" if val is None else val
            except KeyError:
                try:
                    val = getattr(obj, name)
                    return "" if val is None else val
                except AttributeError:
                    return missing(obj, name)
        if isinstance(obj, Mapping):
            # Same key-first order as dicts.
            try:
                val = cast("Mapping[str, Any]", obj)[name]
            except KeyError:
                pass
            else:
                return "" if val is None else val
            val = getattr(obj, name, MISSING)
            if val is not MISSING:
                return "" if val is None else val
            return missing(obj, name)
        val = getattr(obj, name, MISSING)
        if val is not MISSING:
            return "" if val is None else val
        try:
            val = cast("Mapping[str, Any]", obj)[name]
            return "" if val is None else val
        except KeyError, TypeError:
            return missing(obj, name)

    return sandboxed_getattr


def _make_sandboxed_getattr_none(policy: SandboxPolicy):
    """Create a sandboxed version of getattr_preserve_none."""
    from kida.template.helpers import MISSING

    def sandboxed_getattr_none(obj: object, name: str) -> object:
        blocked = (
            _is_attr_blocked(name, policy)
            if obj is None
            else _blocked_unless_data(obj, name, policy)
        )
        if blocked:
            raise SecurityError(
                f"Access to attribute {name!r} is blocked by sandbox policy",
                code=ErrorCode.BLOCKED_ATTRIBUTE,
                suggestion=f"Remove the attribute access, or add {name!r} to "
                "SandboxPolicy(allowed_attributes=...) if you trust this template.",
            )
        if obj is not None and _is_type_blocked(obj, policy):
            raise SecurityError(
                f"Access to objects of type {type(obj).__name__!r} is blocked by sandbox policy",
                code=ErrorCode.BLOCKED_TYPE,
                suggestion=f"Remove {type(obj).__name__!r} from SandboxPolicy(blocked_types=...) "
                "if you trust this template, or avoid passing objects of this type to the template.",
            )
        if type(obj) is dict:
            d = cast("dict[str, Any]", obj)
            val = d.get(name, MISSING)
            if val is not MISSING:
                return val
            val = getattr(obj, name, MISSING)
            if val is not MISSING:
                return val
            return None
        if isinstance(obj, dict):
            d = cast("dict[str, Any]", obj)
            try:
                return d[name]
            except KeyError:
                try:
                    return getattr(obj, name)
                except AttributeError:
                    return None
        if isinstance(obj, Mapping):
            # Same key-first order as dicts.
            try:
                return cast("Mapping[str, Any]", obj)[name]
            except KeyError:
                pass
            try:
                return getattr(obj, name)
            except AttributeError:
                return None
        val = getattr(obj, name, MISSING)
        if val is not MISSING:
            return val
        try:
            return cast("Mapping[str, Any]", obj)[name]
        except KeyError, TypeError:
            return None

    return sandboxed_getattr_none


def _make_sandboxed_range(policy: SandboxPolicy):
    """Create a range() that enforces max_range."""
    max_range = policy.max_range

    def sandboxed_range(*args: int) -> range:
        r = range(*args)
        size = range_length(r)
        if size > max_range:
            raise SecurityError(
                f"range() size {size} exceeds sandbox limit of {max_range}",
                code=ErrorCode.RANGE_LIMIT,
                suggestion=f"Reduce the range size, or increase "
                f"SandboxPolicy(max_range={max_range * 10}) if this is intentional.",
            )
        return r

    return sandboxed_range


@dataclass
class SandboxedEnvironment(Environment):
    """Environment subclass that enforces sandbox restrictions.

    All templates compiled by this environment use sandboxed attribute access,
    restricted builtins, and policy-enforced limits.

    The sandbox intercepts:
    - Attribute access (blocks __dunder__, unsafe types)
    - ``__import__`` (disabled by default)
    - ``range()`` (size-limited)
    - Template output (optional size limit)

    Example::

        env = SandboxedEnvironment()
        tmpl = env.from_string("{{ user.name }}")
        tmpl.render(user={"name": "Alice"})  # OK

        tmpl = env.from_string("{{ user.__class__.__mro__ }}")
        tmpl.render(user="hello")  # raises SecurityError

    Custom policy::

        from kida.sandbox import SandboxPolicy
        policy = SandboxPolicy(allowed_attributes=frozenset({"name", "email"}))
        env = SandboxedEnvironment(sandbox_policy=policy)

    """

    sandbox_policy: SandboxPolicy | None = None
    # Tighter arithmetic size limits than a plain Environment (see Environment).
    max_int_bits: int | None = SANDBOX_MAX_INT_BITS
    max_sequence_size: int | None = SANDBOX_MAX_SEQUENCE_SIZE
    _sandbox_marker: object = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._sandbox_marker = object()
        self._sandbox_policy = self.sandbox_policy or DEFAULT_POLICY
        super().__post_init__()
        # Replace range() in globals with sandboxed version
        self.globals["range"] = _make_sandboxed_range(self._sandbox_policy)

    def _get_sandbox_policy(self) -> SandboxPolicy:
        return self._sandbox_policy

    def _get_sandbox_marker(self) -> object:
        return self._sandbox_marker


def _make_sandboxed_call(
    policy: SandboxPolicy,
    *,
    namespace: dict[str, Any] | None = None,
    sandbox_marker: object = _DEFAULT_SANDBOX_MARKER,
    trusted_callables: Callable[[], Iterable[object]] = _no_trusted_callables,
):
    """Create a call interceptor that blocks unsafe callables.

    When ``policy.allow_calling`` is None, non-blocked callable types are
    permitted (attribute-level checks are still enforced). When set to a
    frozenset of type names, only instances of those types may be called.
    Blocked types (function, type, code) are always denied unless the callable
    is an application-registered environment global or a function compiled
    inside this template namespace. The explicit ``allow_calling`` policy is
    still applied to those trusted callables when configured.
    """

    def sandboxed_call(func: Any, *args: Any, **kwargs: Any) -> Any:
        trusted = any(func is candidate for candidate in trusted_callables())
        if not trusted and type(func) is _FUNCTION_TYPE:
            function_globals = func.__globals__
            trusted = function_globals is namespace or (
                function_globals.get("_kida_sandbox_marker") is sandbox_marker
            )
        # Always block calls to fundamentally unsafe types
        if not trusted and _is_type_blocked(func, policy):
            raise SecurityError(
                f"Calling objects of type {type(func).__name__!r} is blocked by sandbox policy",
                code=ErrorCode.BLOCKED_CALLABLE,
                suggestion=f"Remove {type(func).__name__!r} from SandboxPolicy(blocked_types=...) "
                "if you trust this template, or avoid passing callables of this type.",
            )
        # If allow_calling is set, enforce the allowlist
        if policy.allow_calling is not None:
            type_name = type(func).__name__
            if type_name not in policy.allow_calling:
                raise SecurityError(
                    f"Calling objects of type {type_name!r} is not permitted by sandbox policy",
                    code=ErrorCode.BLOCKED_CALLABLE,
                    suggestion=f"Add {type_name!r} to "
                    "SandboxPolicy(allow_calling=frozenset({...})) to permit calls to this type.",
                )
        return func(*args, **kwargs)

    return sandboxed_call


def _make_sandboxed_optional_call(sandboxed_call: Callable[..., Any]):
    """Preserve optional-call short circuiting while enforcing call policy."""
    from kida.template.helpers import UNDEFINED

    def sandboxed_optional_call(
        callee: Callable[..., object] | object | None,
        *args: object,
        **kwargs: object,
    ) -> object:
        if callee is None or callee is UNDEFINED:
            return UNDEFINED
        return sandboxed_call(callee, *args, **kwargs)

    return sandboxed_optional_call


def patch_template_namespace(
    namespace: dict[str, Any],
    policy: SandboxPolicy,
    *,
    sandbox_marker: object = _DEFAULT_SANDBOX_MARKER,
    trusted_callables: Callable[[], Iterable[object]] = _no_trusted_callables,
) -> None:
    """Patch a template namespace dict to enforce sandbox restrictions.

    Called by Template.__init__ when the environment is a SandboxedEnvironment.
    Replaces unsafe functions with sandboxed versions.
    """
    # Keep the environment's undefined policy after installing access checks.
    from kida.template.helpers import strict_getattr

    namespace["_getattr"] = _make_sandboxed_getattr(
        policy, strict=namespace.get("_getattr") is strict_getattr
    )
    namespace["_getattr_none"] = _make_sandboxed_getattr_none(policy)

    # Replace call helper with sandboxed version that blocks unsafe callables
    sandboxed_call = _make_sandboxed_call(
        policy,
        namespace=namespace,
        sandbox_marker=sandbox_marker,
        trusted_callables=trusted_callables,
    )
    namespace["_sandboxed_call"] = sandboxed_call
    namespace["_optional_call"] = _make_sandboxed_optional_call(sandboxed_call)
    namespace["_kida_sandbox_marker"] = sandbox_marker

    # Restrict builtins
    if policy.allow_import:
        namespace["__builtins__"] = {"__import__": __import__}
    else:
        namespace["__builtins__"] = {}

    # Replace range with size-limited version
    namespace["_range"] = _make_sandboxed_range(policy)

    # Remove direct env access
    namespace.pop("_env", None)
