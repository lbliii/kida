"""Stable identity of the Kida template language.

``DIALECT_ID`` changes only when the language changes: a new tag, a changed
closer or argument shape, a filter or test signature, or a trap that would
make yesterday's template mean something else. Bugfixes and new diagnostics
do not bump it.

``kida._dialect`` re-exports the same constant so existing imports keep
working. New code should import it from this module.

The content digest is not stored here. ``kida syntax --json`` builds the
manifest, and ``dialect_digest`` in ``kida --version --json`` is the sha256
of that document. This module does not import the generator.
"""

from __future__ import annotations

__all__ = ["DIALECT_ID"]

DIALECT_ID = "kida-1"
