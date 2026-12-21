---
title: "Load Kida templates from files and search paths"
description: "Choose a template loader and set the directories it searches when your app requests a file."
draft: false
weight: 10
lang: en
type: doc
tags:
- usage
- loaders
keywords:
- loaders
- filesystem
- dict
- choice
- prefix
- loading
icon: folder
nav_title: "Loading Templates"
---

# Load Kida templates from files and search paths

Use `env.from_string(source)` for a short snippet. For a file,
give the environment a loader and pass a name relative to its search
directory to `get_template()`. [Run the file example](/docs/get-started/quickstart/).

## FileSystemLoader

Load templates from filesystem directories:

```python
from kida import Environment, FileSystemLoader

# Single directory
env = Environment(loader=FileSystemLoader("templates/"))

# Multiple directories (searched in order)
env = Environment(loader=FileSystemLoader([
    "templates/",
    "shared/templates/",
]))

# Load a template
template = env.get_template("page.html")
template = env.get_template("components/button.html")
```

### Search Order

Directories are searched in order. First match wins:

```python
loader = FileSystemLoader([
    "themes/custom/",    # Checked first
    "themes/default/",   # Fallback
])
```

### List Templates

`FileSystemLoader.list_templates()` recursively lists files ending in `.html`,
`.xml`, or `.kida`. It returns sorted, deduplicated relative POSIX paths across
all search directories; when loading a name found in multiple directories,
the first matching directory still wins.

```python
loader = FileSystemLoader("templates/")
templates = loader.list_templates()
# ['base.html', 'components/card.kida', 'docs/reference.xml', 'pages/home.html']
```

## DictLoader

Load templates from an in-memory dictionary:

```python
from kida import Environment, DictLoader

loader = DictLoader({
    "base.html": "<html>{% block content %}{% end %}</html>",
    "page.html": "{% extends 'base.html' %}{% block content %}Hi{% end %}",
})

env = Environment(loader=loader)
template = env.get_template("page.html")
```

Useful for:

- Testing
- Embedded templates
- Dynamic template generation

## ChoiceLoader

Try multiple loaders in order, returning the first match. Useful for theme fallback patterns:

```python
from kida import Environment, FileSystemLoader, ChoiceLoader

loader = ChoiceLoader([
    FileSystemLoader("themes/custom/"),
    FileSystemLoader("themes/default/"),
])

env = Environment(loader=loader)

# Looks in custom/ first, then falls back to default/
template = env.get_template("page.html")
```

You can mix loader types:

```python
loader = ChoiceLoader([
    DictLoader({"override.html": "<p>In-memory override</p>"}),
    FileSystemLoader("templates/"),
])
```

## PrefixLoader

Namespace templates by prefix, delegating to per-prefix loaders. Useful for plugin and multi-app architectures:

```python
from kida import Environment, FileSystemLoader, PrefixLoader

loader = PrefixLoader({
    "app": FileSystemLoader("templates/app/"),
    "admin": FileSystemLoader("templates/admin/"),
    "shared": DictLoader({"header.html": "<header>Shared</header>"}),
})

env = Environment(loader=loader)

# Routes by prefix (delimiter is "/")
env.get_template("app/index.html")      # → templates/app/index.html
env.get_template("admin/users.html")    # → templates/admin/users.html
env.get_template("shared/header.html")  # → DictLoader
```

Custom delimiter:

```python
loader = PrefixLoader({"app": loader1, "admin": loader2}, delimiter=":")
env.get_template("app:index.html")
```

## PackageLoader

Load templates from an installed Python package. Uses `importlib.resources` so templates are found regardless of installation path (pip, editable installs, zipped eggs):

```python
from kida import Environment, PackageLoader

# Package structure:
# my_app/
#   __init__.py
#   templates/
#     base.html
#     pages/
#       index.html

loader = PackageLoader("my_app", "templates")
env = Environment(loader=loader)

template = env.get_template("base.html")
template = env.get_template("pages/index.html")
```

Useful for:

- Framework default templates (admin, error pages)
- Distributable themes (`pip install my-theme`)
- Plugin templates namespaced by package

Combine with `ChoiceLoader` to allow user overrides:

```python
from kida import ChoiceLoader, FileSystemLoader, PackageLoader

loader = ChoiceLoader([
    FileSystemLoader("templates/"),           # User overrides (checked first)
    PackageLoader("my_framework", "defaults"), # Framework defaults (fallback)
])
```

## FunctionLoader

Wrap any callable as a loader. The simplest way to create a custom loading strategy:

```python
from kida import Environment, FunctionLoader

def load(name):
    if name == "greeting.html":
        return "Hello, {{ name }}!"
    return None  # Not found

env = Environment(loader=FunctionLoader(load))
template = env.get_template("greeting.html")
```

The function can return:

- `str` — Template source (filename defaults to `"<function>"`)
- `tuple[str, str | None]` — `(source, filename)` for custom error messages
- `None` — Template not found (raises `TemplateNotFoundError`)

```python
# With custom filename for better error messages
def load_from_cms(name):
    source = cms_client.get_template(name)
    if source:
        return source, f"cms://{name}"
    return None

env = Environment(loader=FunctionLoader(load_from_cms))
```

## from_string()

Compile a template from a string (not cached):

```python
env = Environment()
template = env.from_string("Hello, {{ name }}!")
html = template.render(name="World")
```

## Custom Loaders

Implement the Loader protocol. Kida checks it when the loader is passed to `Environment` or assigned to `env.loader`: `get_source(name)` and `list_templates()` must both be callable in that shape, or registration raises `TypeError`.

```python
from kida import Environment, TemplateNotFoundError

class DatabaseLoader:
    def __init__(self, connection):
        self.conn = connection

    def get_source(self, name: str) -> tuple[str, str | None]:
        """Return (source, filename) for template."""
        row = self.conn.execute(
            "SELECT source FROM templates WHERE name = ?", (name,)
        ).fetchone()

        if not row:
            raise TemplateNotFoundError(f"Template '{name}' not found")

        return row[0], f"db://{name}"

    def list_templates(self) -> list[str]:
        """Return all available template names."""
        rows = self.conn.execute("SELECT name FROM templates").fetchall()
        return sorted(row[0] for row in rows)

# Usage
env = Environment(loader=DatabaseLoader(db_connection))
```

## Template Caching

Templates are compiled once and cached:

```python
env = Environment(
    loader=FileSystemLoader("templates/"),
    cache_size=400,      # Max cached templates
    auto_reload=True,    # Check for source changes
)

# Check cache stats
info = env.cache_info()
print(info["template"])
# {'size': 5, 'max_size': 400, 'hits': 100, 'misses': 5}
```

### Auto-Reload

With `auto_reload=True` (default), Kida checks if template source changed:

```python
# Development: auto-reload enabled
env = Environment(auto_reload=True)

# Production: disable for performance
env = Environment(auto_reload=False)
```

### Clear Cache

```python
# Clear all templates
env.clear_template_cache()

# Clear specific templates
env.clear_template_cache(["base.html", "page.html"])
```

## Bytecode Cache

For cold-start performance, enable bytecode caching:

```python
from kida import Environment, FileSystemLoader
from kida.bytecode_cache import BytecodeCache

env = Environment(
    loader=FileSystemLoader("templates/"),
    bytecode_cache=BytecodeCache("__pycache__/kida/"),
)
```

Compiled bytecode is persisted to disk and loaded on subsequent runs. Treat the
cache directory as trusted application-owned state, just like Python bytecode:
do not place it on a shared or user-writable path.

Kida also persists compiler-warning facts with the bytecode, so
`Template.warnings` and emitted Python warnings are identical whether a template
is compiled from source or loaded from cache. Component call-validation warnings
are recomputed against the current imported component signatures. Cache records
are versioned; incompatible or malformed records are treated as misses and
replaced atomically.

### Frozen and Read-Only Apps

When no `bytecode_cache` is passed, a `FileSystemLoader` environment caches in
`<first path>/__pycache__/kida/`. Inside a frozen app (PyInstaller and similar),
or when that directory is not writable, Kida uses a per-user cache directory
instead (`~/Library/Caches/kida` on macOS, `$XDG_CACHE_HOME/kida` or
`~/.cache/kida` on Linux, `%LOCALAPPDATA%\kida` on Windows). It never writes
inside the app bundle, and a cache that cannot be created is skipped.

Kida ships a PyInstaller hook, so `pyinstaller` collects Kida's built-in
templates and package metadata without `--collect-data` or `--copy-metadata`
flags. Your own template directories still need `--add-data` (or the
equivalent in your spec file). If a `PackageLoader` directory was not
collected, Kida raises `TemplateNotFoundError` and says so.

## See Also

- [[docs/reference/api|API Reference]] — Environment, loaders
- [[docs/extending/custom-loaders|Custom Loaders]] — Build custom loaders
- [[docs/about/performance|Performance]] — Caching optimization
