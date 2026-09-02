"""Helpers shared by adapters that shell out to a CLI binary.

Extracted once a third adapter would have needed to copy roughly the same 80
lines a third time. Only what is genuinely identical between the existing two
lives here -- where they differ (probe validation, staging, ambient-context
handling, failure reasons) that difference stays in the adapter.
"""

import shutil
import subprocess
import tempfile
from pathlib import Path

from . import Check, RunSpec, allowlisted_env

PROBE_PROMPT = "Reply with exactly the word: pong"


def capture(argv: list[str], env_names: tuple[str, ...], timeout: float):
    try:
        return subprocess.run(
            argv,
            env=allowlisted_env(env_names),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def read_version(binary: str, env_names: tuple[str, ...]) -> str | None:
    completed = capture([binary, "--version"], env_names, timeout=30)
    if completed is None or completed.returncode != 0:
        return None
    return completed.stdout.strip() or None


def binary_check(binary: str) -> Check:
    """Reports the path with the home directory folded back to ``~``.

    The standard installer puts the binary under the user's home, so the full
    path carries the account name, and doctor output is the kind of thing that
    gets pasted into an issue.
    """
    found = shutil.which(binary)
    if found is None:
        return Check("binary", False, f"{binary} is not on PATH")
    return Check("binary", True, tilde(found))


def version_check(version: str | None) -> Check:
    if version is None:
        return Check("version", False, "could not read the version")
    return Check("version", True, version)


def probe(run, model: str, timeout: float):
    """Spend one very small run against a scratch directory of its own."""
    with tempfile.TemporaryDirectory(prefix="skill-eval-doctor-") as directory:
        spec = RunSpec(
            prompt=PROBE_PROMPT, cwd=Path(directory), model=model, timeout_seconds=timeout
        )
        return run(spec)


def tilde(path: str) -> str:
    home = str(Path.home())
    return f"~{path[len(home):]}" if path.startswith(home) else path


def as_int(value) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def as_text(value) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value if isinstance(value, str) else ""
