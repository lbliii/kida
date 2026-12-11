"""Kida's version, available without installed package metadata.

Frozen apps (PyInstaller and similar) and ad-hoc embeds may ship Kida without
its ``.dist-info`` directory. Reading the version from this module keeps
``kida.__version__`` and the bytecode cache key identical at build time and at
runtime. ``tests/test_release_contract.py`` keeps it equal to ``pyproject.toml``.
"""

from __future__ import annotations

__version__ = "0.13.1"
