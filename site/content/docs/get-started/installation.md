---
title: "Install kida-templates with pip or uv"
description: "Install Kida for a Python application or set up a source checkout to work on the engine."
draft: false
weight: 10
lang: en
type: doc
tags:
- installation
keywords:
- install
- pip
- uv
- python 3.14
icon: download
nav_title: "Installation"
---

# Install kida-templates with pip or uv

## Requirements

Use Python 3.14 or later. Kida has no runtime dependencies.
Check with `python --version` in your virtual environment. If you need
a fresh one, run `python -m venv .venv` and activate it with
`source .venv/bin/activate` on macOS or Linux, or `.venv\Scripts\Activate.ps1`
in Windows PowerShell.

## Install

Use pip in an active environment or uv in a project. The package name
is `kida-templates`. The Python import is `kida`. Installing from source
tracks development and can include unreleased changes.

:::{tab-set}
:::{tab-item} uv

```bash
uv add kida-templates
```

:::{/tab-item}

:::{tab-item} pip

```bash
python -m pip install kida-templates
```

:::{/tab-item}

:::{tab-item} From Source

```bash
git clone https://github.com/lbliii/kida.git
cd kida
python -m pip install -e .
```

Or with [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/lbliii/kida.git
cd kida
uv sync
```

:::{/tab-item}
:::{/tab-set}

## Verify Installation

Use the same interpreter you’ll use for the script. In a uv project,
replace `python` with `uv run python`.

```bash
python -c "import kida; print(kida.__version__)"
```

## Python 3.14t (Free-Threading)

The standard Python build runs all the [first examples](/docs/get-started/). To try concurrent rendering without the GIL (PEP 703), use a free-threaded build.

1. Install free-threaded Python 3.14

Look for `python3.14t` or the "free-threaded" installer option.

2. Install Kida normally

Use pip or uv as shown above.

3. Render templates concurrently

Use true parallelism with `ThreadPoolExecutor` or similar.

```python
from concurrent.futures import ThreadPoolExecutor
from kida import Environment

env = Environment()
template = env.from_string("Hello, {{ name }}!")

# With the GIL disabled, the workers can render in parallel.
with ThreadPoolExecutor(max_workers=4) as executor:
    results = list(executor.map(
        lambda n: template.render(name=n),
        ["Alice", "Bob", "Charlie", "Diana"]
    ))
```

See [[docs/about/thread-safety|Thread Safety]] for details on Kida's free-threading support.

## Next Steps

[Render a menu item](/docs/get-started/) or [load the menu from a file](/docs/get-started/quickstart/).
