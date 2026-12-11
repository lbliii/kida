"""Compatibility re-export of the dialect identity.

``DIALECT_ID`` is defined in :mod:`kida.dialect`. This module keeps working
for existing imports. New code should import it from ``kida.dialect``.
"""

from __future__ import annotations

from kida.dialect import DIALECT_ID

__all__ = ["DIALECT_ID"]
