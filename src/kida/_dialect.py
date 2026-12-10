"""Stable identity of the Kida template language.

``DIALECT_ID`` changes only when the language changes: a new tag, a changed
closer or argument shape, a filter or test signature, or a trap that would
make yesterday's template mean something else. Bugfixes and new diagnostics
do not bump it.

The content digest of the syntax manifest is not part of this module.
``kida syntax --json`` (not shipped yet) owns that digest, and a dialect
bump regenerates the manifest in the same change.
"""

from __future__ import annotations

DIALECT_ID = "kida-1"
