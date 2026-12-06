"""Kida Environment — central configuration and template management.

The Environment is the central hub for all template operations:

- **Configuration**: Delimiters, autoescape, strict mode
- **Loading**: File system, dict, or custom loaders
- **Caching**: LRU caches for templates and fragments
- **Extensibility**: Custom filters, tests, and global variables

Thread-Safety:
Environment is designed for concurrent access:
- Copy-on-write for `add_filter()`, `add_test()`, `add_global()`
- Lock-free LRU cache with atomic pointer swaps
- Immutable configuration after construction

Public API:
- `Environment`: Central configuration class
- `FileSystemLoader`: Load templates from directories
- `DictLoader`: Load templates from memory (testing)
- `FilterRegistry`: Dict-like interface for filters/tests
- `Loader`, `Filter`, `Test`: Protocols checked when a loader, filter, or test is registered

Exceptions:
- `TemplateError`: Base exception for all template errors
- `TemplateNotFoundError`: Template not found by loader
- `TemplateSyntaxError`: Parse-time syntax error
- `UndefinedError`: Undefined variable in strict mode

Example:
    >>> from kida import Environment, FileSystemLoader
    >>> env = Environment(
    ...     loader=FileSystemLoader("templates/"),
    ...     autoescape=True,
    ...     strict=True,
    ... )
    >>> env.add_filter("upper", str.upper)
    >>> template = env.get_template("page.html")
    >>> template.render(title="Hello")

"""

from kida.environment.core import Environment
from kida.environment.loaders import (
    ChoiceLoader,
    DictLoader,
    FileSystemLoader,
    FunctionLoader,
    PackageLoader,
    PrefixLoader,
)
from kida.environment.protocols import Filter, Loader, Test
from kida.environment.registry import FilterRegistry
from kida.exceptions import (
    CoercionWarning,
    ComponentWarning,
    ErrorCode,
    KidaWarning,
    MigrationWarning,
    PrecedenceWarning,
    SourceSnippet,
    TemplateError,
    TemplateNotFoundError,
    TemplateRuntimeError,
    TemplateSyntaxError,
    TemplateWarning,
    UndefinedError,
    build_source_snippet,
)

__all__ = [
    "ChoiceLoader",
    "CoercionWarning",
    "ComponentWarning",
    "DictLoader",
    "Environment",
    "ErrorCode",
    "FileSystemLoader",
    "Filter",
    "FilterRegistry",
    "FunctionLoader",
    "KidaWarning",
    "Loader",
    "MigrationWarning",
    "PackageLoader",
    "PrecedenceWarning",
    "PrefixLoader",
    "SourceSnippet",
    "TemplateError",
    "TemplateNotFoundError",
    "TemplateRuntimeError",
    "TemplateSyntaxError",
    "TemplateWarning",
    "Test",
    "UndefinedError",
    "build_source_snippet",
]
