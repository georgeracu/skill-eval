"""Workspace, iteration, and sandbox layout.

Directory names are the blindness mechanism: cases are ``eval-<id>`` and runs
are ``run-1`` / ``run-2``, so neither a runner nor the operator can read the arm
of the comparison from a path. The mapping lives in ``manifest.json``, which is
written only once every run in the case has been graded.
"""

import json
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from random import Random

from . import SkillEvalError

WORKSPACE_SUFFIX = "-workspace"
ITERATION_PREFIX = "iteration-"
CASE_PREFIX = "eval-"
RUN_PREFIX = "run-"
SNAPSHOT_DIR = "skill-snapshot"
MANIFEST = "manifest.json"
GRADING = "grading.json"

_ITERATION = re.compile(rf"^{ITERATION_PREFIX}(\d+)$")
_CASE = re.compile(rf"^{CASE_PREFIX}(\d+)$")


class WorkspaceError(SkillEvalError):
    """The workspace cannot hold the artefacts the harness is about to write."""


def workspace_for(skill_path: Path) -> Path:
    return skill_path.parent / f"{skill_path.name}{WORKSPACE_SUFFIX}"


def iteration_dir(workspace: Path, number: int) -> Path:
    return workspace / f"{ITERATION_PREFIX}{number}"


def next_iteration(workspace: Path) -> int:
    numbers = [
        int(match.group(1))
        for path in workspace.glob(f"{ITERATION_PREFIX}*")
        if path.is_dir() and (match := _ITERATION.match(path.name))
    ]
    return max(numbers, default=0) + 1


def case_dir(iteration: Path, case_id: int) -> Path:
    return iteration / f"{CASE_PREFIX}{case_id}"


def case_dirs(iteration: Path) -> list[Path]:
    found = [
        (int(match.group(1)), path)
        for path in iteration.glob(f"{CASE_PREFIX}*")
        if path.is_dir() and (match := _CASE.match(path.name))
    ]
    return [path for _, path in sorted(found)]


def run_dirs(case: Path, count: int) -> list[Path]:
    return [case / f"{RUN_PREFIX}{index}" for index in range(1, count + 1)]


def assign_arms(configs: list[str], rng: Random) -> dict[str, str]:
    """Map run directory names to configurations in an order the runner cannot predict."""
    shuffled = list(configs)
    rng.shuffle(shuffled)
    return {f"{RUN_PREFIX}{index}": config for index, config in enumerate(shuffled, start=1)}


@dataclass(frozen=True)
class Sandbox:
    root: Path
    cwd: Path
    skill_dir: Path | None


def build_sandbox(
    files_root: Path | None = None,
    files: list[str] | tuple[str, ...] = (),
    skill_bundle: Path | None = None,
) -> Sandbox:
    """Create a fresh working directory holding the case inputs and an empty outputs/.

    The staged skill copy sits beside the working directory rather than inside it,
    so under ``acceptEdits`` a run cannot write to the bundle it is being measured on.
    """
    root = Path(tempfile.mkdtemp(prefix="skill-eval-"))
    cwd = root / "sandbox"
    (cwd / "outputs").mkdir(parents=True)

    for relative in files:
        if files_root is None:
            raise WorkspaceError("case declares input files but no root to copy them from")
        source = files_root / relative
        if not source.exists():
            raise WorkspaceError(f"input file not found: {source}")
        destination = cwd / Path(relative).name
        if destination.exists():
            raise WorkspaceError(f"two input files would both land at {destination.name}")
        if source.is_dir():
            shutil.copytree(source, destination)
        else:
            shutil.copy2(source, destination)

    skill_dir = None
    if skill_bundle is not None:
        skill_dir = root / "skill" / skill_bundle.name
        shutil.copytree(skill_bundle, skill_dir)

    return Sandbox(root=root, cwd=cwd, skill_dir=skill_dir)


def collect_outputs(sandbox: Sandbox, run_dir: Path) -> Path:
    destination = run_dir / "outputs"
    destination.mkdir(parents=True, exist_ok=True)
    produced = sandbox.cwd / "outputs"
    if produced.is_dir():
        shutil.copytree(produced, destination, dirs_exist_ok=True)
    return destination


def teardown(sandbox: Sandbox) -> None:
    shutil.rmtree(sandbox.root, ignore_errors=True)


def manifest_path(case: Path) -> Path:
    return case / MANIFEST


def write_manifest(case: Path, slug: str, arms: dict[str, str]) -> Path:
    """Record which run held which arm. Refuses to run ahead of the grading."""
    ungraded = sorted(name for name in arms if not (case / name / GRADING).is_file())
    if ungraded:
        raise WorkspaceError(
            f"{case.name}: refusing to write the manifest before {', '.join(ungraded)} are graded"
        )
    path = manifest_path(case)
    path.write_text(json.dumps({"slug": slug, **arms}, indent=2) + "\n", encoding="utf-8")
    return path


def snapshot(skill_path: Path, workspace: Path) -> Path:
    destination = workspace / SNAPSHOT_DIR
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(skill_path, destination)
    return destination


def snapshot_path(workspace: Path) -> Path:
    return workspace / SNAPSHOT_DIR
