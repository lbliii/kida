"""Run risky Python in a child process under a polling memory watchdog.

macOS ignores RLIMIT_AS, so the parent polls the child's resident size with
`ps` and kills its whole process group when it passes the limit or the wall
clock runs out. A regression that makes a test allocate without bound then kills
the child, not the machine.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass

POLL_SECONDS = 0.02


@dataclass(frozen=True)
class GuardedRun:
    """Outcome of one watched child process."""

    returncode: int
    stdout: str
    stderr: str
    killed_for: str | None  # "memory", "time" or None
    peak_rss_mb: float
    elapsed_s: float


def _rss_kb(pid: int) -> int:
    try:
        out = subprocess.run(
            ["ps", "-o", "rss=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=False,
            timeout=5,
        ).stdout.strip()
    except subprocess.TimeoutExpired:
        return 0
    return int(out) if out.isdigit() else 0


def run_python_guarded(
    script: str,
    *args: str,
    rss_limit_mb: int = 2048,
    wall_seconds: float = 120.0,
) -> GuardedRun:
    """Run `python -c script args...` and kill it past `rss_limit_mb` or `wall_seconds`."""
    started = time.monotonic()
    peak_kb = 0
    killed_for: str | None = None
    with tempfile.TemporaryFile("w+") as out, tempfile.TemporaryFile("w+") as err:
        proc = subprocess.Popen(
            [sys.executable, "-c", script, *args],
            stdout=out,
            stderr=err,
            text=True,
            start_new_session=True,
        )
        try:
            while proc.poll() is None:
                peak_kb = max(peak_kb, _rss_kb(proc.pid))
                if peak_kb > rss_limit_mb * 1024:
                    killed_for = "memory"
                elif time.monotonic() - started > wall_seconds:
                    killed_for = "time"
                if killed_for:
                    os.killpg(proc.pid, signal.SIGKILL)
                    break
                time.sleep(POLL_SECONDS)
            proc.wait()
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
                proc.wait()
        out.seek(0)
        err.seek(0)
        return GuardedRun(
            returncode=proc.returncode,
            stdout=out.read(),
            stderr=err.read(),
            killed_for=killed_for,
            peak_rss_mb=peak_kb / 1024,
            elapsed_s=time.monotonic() - started,
        )
