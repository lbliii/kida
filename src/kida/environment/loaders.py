"""Template loaders for Kida environment.

Loaders provide template source to the Environment. They implement
`get_source(name)` returning `(source, filename)`.

Built-in Loaders:
- `FileSystemLoader`: Load from filesystem directories
- `DictLoader`: Load from in-memory dictionary (testing/embedded)
- `ChoiceLoader`: Try multiple loaders in order (theme fallback)
- `PrefixLoader`: Namespace templates by prefix (plugin architectures)
- `PackageLoader`: Load from installed Python packages (importlib.resources)
- `FunctionLoader`: Wrap a callable as a loader (quick one-offs)

Custom Loaders:
Implement the Loader protocol. ``Environment`` checks ``get_source(name)`` and
``list_templates()`` when the loader is set and raises ``TypeError`` if either
call would fail:
    ```python
    class DatabaseLoader:
        def get_source(self, name: str) -> tuple[str, str | None]:
            row = db.query("SELECT source FROM templates WHERE name = ?", name)
            if not row:
                raise TemplateNotFoundError(f"Template '{name}' not found")
            return row.source, f"db://{name}"

        def list_templates(self) -> list[str]:
            return [r.name for r in db.query("SELECT name FROM templates")]
    ```

Thread-Safety:
Loaders should be thread-safe for concurrent `get_source()` calls.
Built-in loaders are safe for concurrent reads when their configured sources
remain stable. Do not mutate a `DictLoader`/`PrefixLoader` mapping or loader
list while it is shared. `ChoiceLoader` and `PrefixLoader` inherit their child
loaders' guarantees, and `FunctionLoader` inherits its callable's guarantee.
Filesystem/package updates are outside the loader synchronization contract.

"""

from __future__ import annotations

import importlib.resources
import logging
import stat
from pathlib import Path
from typing import TYPE_CHECKING

from kida.environment.protocols import validate_load_func
from kida.exceptions import TemplateNotFoundError
from kida.utils.template_keys import normalize_template_name

logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from collections.abc import Callable
    from os import stat_result


type FileStamp = tuple[int, int, int, int]
type FileProbe = tuple[str, FileStamp, int]


def file_stamp(st: stat_result) -> FileStamp:
    """Catch same-size replacements even when a writer preserves the mtime."""
    return st.st_mtime_ns, st.st_ctime_ns, st.st_dev, st.st_ino


class FileSystemLoader:
    """Load templates from filesystem directories.

    [Check a missing template](https://lbliii.github.io/kida/docs/troubleshooting/template-not-found/)
    by comparing its requested name with the loader root.

    Searches one or more directories for templates by name. The first matching
    file is returned. Supports arbitrary directory structures and file nesting.

    Attributes:
        _paths: List of Path objects to search
        _encoding: File encoding (default: utf-8)

    Methods:
        get_source(name): Return (source, filename) for template
        list_templates(): Return sorted list of all template names

    Search Order:
        Directories are searched in order. First match wins:
            ```python
            loader = FileSystemLoader(["themes/custom/", "themes/default/"])
            # Looks in themes/custom/ first, then themes/default/
            ```

    Example:
            >>> loader = FileSystemLoader("templates/")
            >>> source, filename = loader.get_source("pages/about.html")
            >>> print(filename)
            'templates/pages/about.html'

            >>> loader = FileSystemLoader(["site/", "shared/"])
            >>> loader.list_templates()
        ['base.html', 'components/card.html', 'pages/home.html']

    Raises:
        TemplateNotFoundError: If template not found in any search path

    """

    __slots__ = ("_encoding", "_paths", "_resolved_bases")

    def __init__(
        self,
        paths: str | Path | list[str | Path],
        encoding: str = "utf-8",
    ):
        if isinstance(paths, (str, Path)):
            paths = [paths]
        self._paths = [Path(p) for p in paths]
        self._encoding = encoding
        # Pre-resolve base paths once — they don't change after construction.
        # Saves one Path.resolve() OS syscall per search path per get_source() call.
        self._resolved_bases = [p.resolve() for p in self._paths]

    def get_source(self, name: str) -> tuple[str, str]:
        """Load template source from filesystem."""
        source, filename, _ = self._get_source_with_probe(name)
        return source, filename

    def _get_source_with_probe(self, name: str) -> tuple[str, str, FileProbe]:
        """Keep the stat from before the read, even if compilation takes time."""
        info = self._resolve_file(name, required=True)
        if info is not None:
            return Path(info[0]).read_text(self._encoding), info[0], info

        raise TemplateNotFoundError(
            f"Template '{name}' not found in: {', '.join(str(p) for p in self._paths)}"
        )

    def resolve_filename(self, name: str) -> str | None:
        """Return the file that get_source() would load, without reading it.

        Kida's template cache calls this to notice when a higher-priority search
        path gains (or loses) a file with the same name. Returns None when no
        search path has the file.
        """
        winner = self._resolve_file(name)
        return winner[0] if winner is not None else None

    def _resolve_file(self, name: str, *, required: bool = False) -> FileProbe | None:
        """Return the winning filename, file stamp and size from one file check."""
        for base, base_resolved in zip(self._paths, self._resolved_bases, strict=True):
            path = base / name
            try:
                path.resolve().relative_to(base_resolved)
            except ValueError:
                if required:
                    raise TemplateNotFoundError(
                        f"Template '{name}' attempts path traversal outside search path"
                    ) from None
                return None
            try:
                st = path.stat()
            except OSError:
                # Like Path.is_file(), continue searching on unreadable entries.
                continue
            if stat.S_ISREG(st.st_mode):
                return str(path), file_stamp(st), st.st_size
        return None

    def list_templates(self) -> list[str]:
        """Recursively list supported templates as sorted relative POSIX paths.

        Includes .html, .xml, and .kida files, deduplicated across search paths.
        """
        templates = set()
        for base in self._paths:
            if base.is_dir():
                for ext in ("*.html", "*.xml", "*.kida"):
                    for path in base.rglob(ext):
                        templates.add(path.relative_to(base).as_posix())
        return sorted(templates)


class DictLoader:
    """Load templates from an in-memory dictionary.

    Maps template names to source strings. Useful for testing, embedded
    templates, or dynamically generated templates.

    Attributes:
        _mapping: Dict mapping template name → source string

    Methods:
        get_source(name): Return (source, None) for template
        list_templates(): Return sorted list of template names

    Note:
        Returns `None` as filename since templates are not file-backed.
        Error messages will show `<template>` instead of a path.
        Concurrent reads are safe while the caller-owned mapping is not mutated.

    Example:
            >>> loader = DictLoader({
            ...     "base.html": "<html>{% block content %}{% end %}</html>",
            ...     "page.html": "{% extends 'base.html' %}{% block content %}Hi{% end %}",
            ... })
            >>> env = Environment(loader=loader)
            >>> env.get_template("page.html").render()
            '<html>Hi</html>'

    Testing:
            >>> loader = DictLoader({"test.html": "{{ x * 2 }}"})
            >>> env = Environment(loader=loader)
            >>> assert env.render("test.html", x=21) == "42"

    Raises:
        TemplateNotFoundError: If template name not in mapping

    """

    __slots__ = ("_mapping",)

    def __init__(self, mapping: dict[str, str]):
        self._mapping = mapping

    def get_source(self, name: str) -> tuple[str, None]:
        if name not in self._mapping:
            from difflib import get_close_matches

            available = list(self._mapping.keys())
            msg = f"Template '{name}' not found"
            matches = get_close_matches(name, available, n=1, cutoff=0.6)
            if matches:
                msg += f". Did you mean '{matches[0]}'?"
            elif available:
                msg += f". Available: {', '.join(available[:10])}"
                if len(available) > 10:
                    msg += f" ... ({len(available)} total)"
            raise TemplateNotFoundError(msg)
        return self._mapping[name], None

    def list_templates(self) -> list[str]:
        return sorted(self._mapping.keys())


class ChoiceLoader:
    """Try multiple loaders in order, returning the first match.

    Useful for theme fallback patterns where a custom theme overrides
    a subset of templates and the default theme provides the rest.

    Search Order:
        Loaders are tried in order. First successful ``get_source()`` wins:
            ```python
            loader = ChoiceLoader([
                FileSystemLoader("themes/custom/"),
                FileSystemLoader("themes/default/"),
            ])
            # Looks in custom/ first, then default/
            ```

    Example:
            >>> custom = DictLoader({"nav.html": "<nav>Custom</nav>"})
            >>> default = DictLoader({
            ...     "nav.html": "<nav>Default</nav>",
            ...     "footer.html": "<footer>Default</footer>",
            ... })
            >>> loader = ChoiceLoader([custom, default])
            >>> env = Environment(loader=loader)
            >>> env.get_template("nav.html").render()     # from custom
            '<nav>Custom</nav>'
            >>> env.get_template("footer.html").render()  # from default
            '<footer>Default</footer>'

    Raises:
        TemplateNotFoundError: If no loader can find the template

    Thread-Safety:
        Safe if all child loaders are thread-safe.
    """

    __slots__ = ("_loaders",)

    def __init__(
        self,
        loaders: list[
            FileSystemLoader
            | DictLoader
            | ChoiceLoader
            | PrefixLoader
            | PackageLoader
            | FunctionLoader
        ],
    ):
        self._loaders = loaders

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Try each loader in order, return first match."""
        source, filename, _ = self._get_source_with_probe(name)
        return source, filename

    def _get_source_with_probe(self, name: str) -> tuple[str, str | None, FileProbe | None]:
        for loader in self._loaders:
            try:
                if type(loader) is FileSystemLoader:
                    return loader._get_source_with_probe(name)
                source, filename = loader.get_source(name)
                return source, filename, None
            except TemplateNotFoundError:
                continue
        raise TemplateNotFoundError(
            f"Template '{name}' not found in any of {len(self._loaders)} loaders"
        )

    def resolve_filename(self, name: str) -> str | None:
        """Return the file of the first child loader that has the name.

        Returns None when the winning child is not file-backed or cannot say,
        so callers fall back to comparing source text.
        """
        return self._resolve_for_reload(name)[0]

    def _resolve_for_reload(self, name: str) -> tuple[str | None, FileProbe | None]:
        """Keep the winning stat only when all candidates so far are built-in files.

        A custom or virtual loader can change its answer between calls, even
        when the fallback file has not changed.
        """
        files_only = True
        for loader in self._loaders:
            if files_only and type(loader) is FileSystemLoader:
                info = loader._resolve_file(name)
                if info is not None:
                    return info[0], info
                continue
            files_only = False
            resolver = getattr(loader, "resolve_filename", None)
            if resolver is not None:
                found = resolver(name)
                if found is not None:
                    return str(found), None
                continue
            try:
                return loader.get_source(name)[1], None
            except TemplateNotFoundError:
                continue
        return None, None

    def list_templates(self) -> list[str]:
        """Merge template lists from all loaders (deduplicated, sorted)."""
        templates: set[str] = set()
        for loader in self._loaders:
            if hasattr(loader, "list_templates"):
                templates.update(loader.list_templates())
        return sorted(templates)


class PrefixLoader:
    """Namespace templates by prefix, delegating to per-prefix loaders.

    Template names are split on a delimiter (default ``/``) and the first
    segment is used to select the appropriate loader. This enables plugin
    and theme architectures where different template sources are isolated
    by namespace.

    Example:
            >>> loader = PrefixLoader({
            ...     "app": FileSystemLoader("templates/app/"),
            ...     "admin": FileSystemLoader("templates/admin/"),
            ...     "shared": DictLoader({"header.html": "<header>Shared</header>"}),
            ... })
            >>> env = Environment(loader=loader)
            >>> env.get_template("app/index.html")     # FileSystemLoader("templates/app/")
            >>> env.get_template("shared/header.html") # DictLoader
            >>> env.get_template("admin/users.html")   # FileSystemLoader("templates/admin/")

    Raises:
        TemplateNotFoundError: If prefix not found or template not in loader

    Thread-Safety:
        Safe if all child loaders are thread-safe.
    """

    __slots__ = ("_delimiter", "_mapping")

    def __init__(
        self,
        mapping: dict[
            str,
            FileSystemLoader
            | DictLoader
            | ChoiceLoader
            | PrefixLoader
            | PackageLoader
            | FunctionLoader,
        ],
        delimiter: str = "/",
    ):
        self._mapping = mapping
        self._delimiter = delimiter

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Split name on delimiter, look up prefix, delegate to loader."""
        if self._delimiter in name:
            prefix, rest = name.split(self._delimiter, 1)
        else:
            prefix = name
            rest = ""

        loader = self._mapping.get(prefix)
        if loader is None:
            available_prefixes = sorted(self._mapping.keys())
            raise TemplateNotFoundError(
                f"Template '{name}': no loader for prefix '{prefix}'. "
                f"Available prefixes: {', '.join(available_prefixes)}"
            )
        return loader.get_source(rest)

    def list_templates(self) -> list[str]:
        """List all templates across all prefixes, with prefix prepended."""
        templates: list[str] = []
        for prefix, loader in self._mapping.items():
            if hasattr(loader, "list_templates"):
                templates.extend(
                    f"{prefix}{self._delimiter}{name}" for name in loader.list_templates()
                )
        return sorted(templates)


class PackageLoader:
    """Load templates from an installed Python package.

    Uses ``importlib.resources`` to locate template files inside a package's
    directory tree. This enables pip-installable packages to ship templates
    that are loadable without knowing the installation path.

    Use Cases:
        - Framework default templates (admin panels, error pages)
        - Distributable themes (``pip install my-theme``)
        - Plugin/extension templates namespaced by package

    Example:
            >>> # Package structure:
            >>> # my_app/
            >>> #   __init__.py
            >>> #   templates/
            >>> #     base.html
            >>> #     pages/
            >>> #       index.html
            >>> loader = PackageLoader("my_app", "templates")
            >>> env = Environment(loader=loader)
            >>> env.get_template("base.html")
            >>> env.get_template("pages/index.html")

    Args:
        package_name: Dotted Python package name (e.g. ``"my_app"``)
        package_path: Subdirectory within the package for templates
            (default: ``"templates"``)
        encoding: File encoding (default: ``"utf-8"``)

    Raises:
        TemplateNotFoundError: If template not found in package
        ModuleNotFoundError: If ``package_name`` is not installed

    Thread-Safety:
        Safe for concurrent reads while installed package resources are stable.
    """

    __slots__ = ("_encoding", "_package_name", "_package_path")

    def __init__(
        self,
        package_name: str,
        package_path: str = "templates",
        encoding: str = "utf-8",
    ):
        self._package_name = package_name
        self._package_path = package_path
        self._encoding = encoding

    def _get_root(self) -> importlib.resources.abc.Traversable:
        """Get the traversable root for the template directory."""
        root = importlib.resources.files(self._package_name)
        for part in self._package_path.split("/"):
            if part:
                root = root.joinpath(part)
        return root

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Load template source from package resources."""
        name = normalize_template_name(name)
        root = self._get_root()
        resource = root.joinpath(name)

        try:
            source = resource.read_text(self._encoding)
        except FileNotFoundError, TypeError, IsADirectoryError:
            raise TemplateNotFoundError(
                f"Template '{name}' not found in package "
                f"'{self._package_name}/{self._package_path}'"
                f"{self._missing_root_hint(root)}"
            ) from None

        # Provide a meaningful filename for error messages
        filename = f"{self._package_name}/{self._package_path}/{name}"
        return source, filename

    def _missing_root_hint(self, root: importlib.resources.abc.Traversable) -> str:
        """Explain a missing template directory, which usually means uncollected data."""
        try:
            present = root.is_dir()
        except OSError, TypeError:
            present = False
        if present:
            return ""
        return (
            f". The package's '{self._package_path}' directory is missing or unreadable."
            " In a frozen app (PyInstaller or similar), collect the package's data"
            " files so its templates are part of the frozen layout."
        )

    def list_templates(self) -> list[str]:
        """List all templates in the package directory.

        Raises:
            TemplateNotFoundError: If the package's template directory is
                missing or unreadable, for example because a frozen app did
                not collect the package's data files.
        """
        root = self._get_root()
        hint = self._missing_root_hint(root)
        if hint:
            raise TemplateNotFoundError(
                f"No templates found in package '{self._package_name}/{self._package_path}'{hint}"
            )
        return sorted(self._walk(root, ""))

    def _walk(self, traversable: importlib.resources.abc.Traversable, prefix: str) -> list[str]:
        """Recursively walk a traversable, collecting file paths."""
        templates: list[str] = []
        try:
            for item in traversable.iterdir():
                name = f"{prefix}{item.name}" if not prefix else f"{prefix}/{item.name}"
                if item.is_file() and not item.name.startswith("."):
                    templates.append(name if prefix else item.name)
                elif item.is_dir() and not item.name.startswith((".", "__")):
                    templates.extend(self._walk(item, name if prefix else item.name))
        except (FileNotFoundError, TypeError) as exc:
            # Package resources may disappear during uninstall/reload, and
            # some Traversable implementations cannot enumerate directories.
            # Keep any entries already discovered and make the fallback
            # diagnosable without turning optional discovery into a failure.
            logger.debug(
                "Package template traversal stopped for %s/%s at %s: %s",
                self._package_name,
                self._package_path,
                prefix or ".",
                exc,
            )
        return templates


class FunctionLoader:
    """Wrap a callable as a template loader.

    The simplest way to create a custom loader. Pass a function that takes
    a template name and returns the source (or ``None`` if not found).

    The function can return either:
        - ``str``: Template source (filename will be ``"<function>"``).
        - ``tuple[str, str | None]``: ``(source, filename)`` for custom
          filenames in error messages.
        - ``None``: Template not found (raises ``TemplateNotFoundError``).

    Example:
            >>> def load(name):
            ...     if name == "greeting.html":
            ...         return "Hello, {{ name }}!"
            ...     return None
            >>> env = Environment(loader=FunctionLoader(load))
            >>> env.get_template("greeting.html").render(name="World")
            'Hello, World!'

    Use with tuple return for better error messages:
            >>> def load(name):
            ...     source = my_cms.get_template(name)
            ...     if source:
            ...         return source, f"cms://{name}"
            ...     return None
            >>> env = Environment(loader=FunctionLoader(load))

    Args:
        load_func: Callable that takes a template name and returns source
            string, ``(source, filename)`` tuple, or ``None``.

    Raises:
        TypeError: If ``load_func`` is not callable or cannot be called as
            ``load_func(name)``.
        TemplateNotFoundError: If ``load_func`` returns ``None``

    Thread-Safety:
        Safe if ``load_func`` is thread-safe.
    """

    __slots__ = ("_load_func",)

    def __init__(
        self,
        load_func: Callable[[str], str | tuple[str, str | None] | None],
    ):
        validate_load_func(load_func)
        self._load_func = load_func

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Call the load function and normalize the result."""
        result = self._load_func(name)

        if result is None:
            raise TemplateNotFoundError(f"Template '{name}' not found")

        if isinstance(result, str):
            return result, "<function>"

        # tuple[str, str | None]
        return result

    def list_templates(self) -> list[str]:
        """FunctionLoader cannot enumerate templates."""
        return []
