"""Append-only JSONL log of taste verdicts.

One verdict per line, written with a single O_APPEND write so concurrent agents
never interleave partial lines on a local filesystem. The log is local state; it
is never uploaded.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from kida.taste.verdict import TasteVerdict, VerdictError

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

__all__ = [
    "DEFAULT_LOG_PATH",
    "LOG_ENV_VAR",
    "VerdictLogError",
    "append_verdict",
    "default_log_path",
    "iter_verdicts",
    "read_verdicts",
]

LOG_ENV_VAR = "TASTE_VERDICT_LOG"
DEFAULT_LOG_PATH = Path(".taste") / "verdicts.jsonl"


class VerdictLogError(ValueError):
    """A line in a verdict log is not a valid v1 verdict."""

    def __init__(self, path: Path, line_number: int, cause: VerdictError) -> None:
        self.path = path
        self.line_number = line_number
        self.errors: tuple[str, ...] = cause.errors
        super().__init__(f"{path}:{line_number}: {cause}")


def default_log_path(env: Mapping[str, str] | None = None) -> Path:
    """Return `$TASTE_VERDICT_LOG` if set, else `.taste/verdicts.jsonl` in the current directory."""
    source = os.environ if env is None else env
    configured = source.get(LOG_ENV_VAR)
    return Path(configured) if configured else DEFAULT_LOG_PATH


def append_verdict(verdict: TasteVerdict, path: Path | str | None = None) -> Path:
    """Append *verdict* to the log (creating it and its folder) and return the log path.

    The verdict was validated when it was constructed, so nothing invalid is written.
    """
    target = Path(path) if path is not None else default_log_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = (verdict.to_json_line() + "\n").encode("utf-8")
    fd = os.open(target, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(fd, view) :]
    finally:
        os.close(fd)
    return target


def iter_verdicts(path: Path | str | None = None) -> Iterator[TasteVerdict]:
    """Yield every verdict in the log, raising VerdictLogError at the first bad line.

    A missing log yields nothing. Blank lines are skipped.
    """
    target = Path(path) if path is not None else default_log_path()
    if not target.exists():
        return
    with target.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                yield TasteVerdict.from_json_line(line)
            except VerdictError as exc:
                raise VerdictLogError(target, number, exc) from exc


def read_verdicts(path: Path | str | None = None) -> list[TasteVerdict]:
    """Return every verdict in the log as a list; see `iter_verdicts`."""
    return list(iter_verdicts(path))
