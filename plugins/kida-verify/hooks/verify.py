"""Run a trusted, installed Kida CLI without importing the project or rendering templates."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

CONFIG = ".kida-verify.json"
MAX_CONFIG_BYTES = 16_384
MAX_OUTPUT_BYTES = 3_000
TIMEOUT_SECONDS = 20


class VerificationError(Exception):
    """The configured verification could not be completed."""


def find_config(cwd: Path) -> Path | None:
    ancestors = (cwd, *cwd.parents)
    root = next((p for p in ancestors if (p / ".git").exists()), cwd)
    for directory in ancestors:
        candidate = directory / CONFIG
        if candidate.is_symlink() or candidate.exists():
            return candidate
        if directory == root:
            break
    return None


def load_config(path: Path) -> tuple[Path, bool]:
    if path.is_symlink() or not path.is_file():
        raise VerificationError(f"{CONFIG} must be a regular file, not a symlink.")
    with path.open("rb") as handle:
        raw = handle.read(MAX_CONFIG_BYTES + 1)
    if len(raw) > MAX_CONFIG_BYTES:
        raise VerificationError(f"{CONFIG} exceeds {MAX_CONFIG_BYTES} bytes.")
    try:
        config = json.loads(raw)
    except (ValueError, RecursionError) as exc:
        raise VerificationError(f"Invalid {CONFIG}: {exc}") from exc
    if not isinstance(config, dict) or config.keys() - {"target", "strict"}:
        raise VerificationError(f"{CONFIG} accepts target and optional strict only.")
    value = config.get("target")
    strict = config.get("strict", False)
    if not isinstance(value, str) or not value or "\x00" in value or not isinstance(strict, bool):
        raise VerificationError(
            "Use a project-relative target directory and an optional strict boolean."
        )
    relative = Path(value)
    root = path.parent
    if relative.is_absolute() or ".." in relative.parts:
        raise VerificationError("target must stay within the configured project.")
    target = (root / relative).resolve()
    if not target.is_relative_to(root) or not target.is_dir():
        raise VerificationError("target must be an existing template directory inside the project.")
    return target, strict


def check_inventory(target: Path) -> None:
    """Do not follow symlinks or report success for a non-template folder."""

    def onerror(exc: OSError) -> None:
        raise exc

    count = 0
    for directory, subdirs, files in os.walk(target, followlinks=False, onerror=onerror):
        base = Path(directory)
        for name in sorted(subdirs):
            if (base / name).is_symlink():
                raise VerificationError(f"Symlinked template directory: {base / name}")
        for name in sorted(files):
            candidate = base / name
            if candidate.suffix in {".html", ".kida"}:
                if candidate.is_symlink() or not candidate.is_file():
                    raise VerificationError(f"Template is not a regular file: {candidate}")
                count += 1
    if not count:
        raise VerificationError("target contains no .html or .kida templates.")


def verify(config: Path) -> str:
    target, strict = load_config(config)
    check_inventory(target)
    search = os.pathsep.join(entry for entry in os.get_exec_path() if Path(entry).is_absolute())
    binary = shutil.which("kida", path=search) if search else None
    if binary is None:
        raise VerificationError(
            "Kida was not found on the hook PATH. Install kida-templates and restart the client."
        )
    args = [binary, "check", str(target), "--validate-calls"]
    if strict:
        args.append("--strict")

    with tempfile.TemporaryFile() as out:
        try:
            result = subprocess.run(
                args,
                cwd=config.parent,
                stdin=subprocess.DEVNULL,
                stdout=out,
                stderr=subprocess.STDOUT,
                timeout=TIMEOUT_SECONDS,
                check=False,
                env={k: v for k, v in os.environ.items() if not k.startswith("PYTHON")},
            )
        except subprocess.TimeoutExpired as exc:
            raise VerificationError(f"kida check timed out after {TIMEOUT_SECONDS}s.") from exc
        out.seek(max(0, out.tell() - MAX_OUTPUT_BYTES))
        detail = out.read(MAX_OUTPUT_BYTES).decode(errors="replace").strip()
        if result.returncode != 0:
            raise VerificationError(
                f"kida check failed (exit {result.returncode}).\n{detail}".rstrip()
            )
    return detail


def hook() -> int:
    try:
        payload = json.load(sys.stdin)
        if not isinstance(payload, dict) or payload.get("hook_event_name") != "Stop":
            return 0
        retry = payload.get("stop_hook_active")
        cwd = Path(payload["cwd"])
        if not isinstance(retry, bool) or not cwd.is_absolute() or not cwd.is_dir():
            return 0
        cwd = cwd.resolve()
    except KeyError, TypeError, ValueError, OSError, RuntimeError:
        return 0

    try:
        config = find_config(cwd)
        if config is not None:
            verify(config)
    except (VerificationError, OSError, RuntimeError, ValueError) as exc:
        detail = str(exc)[:MAX_OUTPUT_BYTES]
        if retry:
            sys.stdout.write(
                json.dumps({"systemMessage": f"Kida check still fails after one retry. {detail}"})
                + "\n"
            )
            return 0
        sys.stderr.write(f"Kida verification did not pass. Fix or report this check.\n{detail}\n")
        return 2
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hook", action="store_true", help="Read Stop event from stdin")
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="Project directory for a manual check"
    )
    options = parser.parse_args()
    if options.hook:
        return hook()
    try:
        if not options.root.is_dir():
            raise VerificationError("--root must name an existing directory.")
        config = find_config(options.root.resolve())
        if config is None:
            raise VerificationError(f"No {CONFIG} found. Configure a template directory first.")
        detail = verify(config)
        if detail:
            sys.stdout.write(detail + "\n")
        sys.stdout.write("Kida template and component-call checks passed.\n")
    except (VerificationError, OSError, RuntimeError, ValueError) as exc:
        sys.stderr.write(f"{exc}\n")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
