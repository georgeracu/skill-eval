"""Workspace, iteration, and sandbox layout.

Directory names are the blindness mechanism: cases are ``eval-<id>`` and runs
are ``run-1`` / ``run-2``, so neither a runner nor the operator can read the arm
of the comparison from a path. The mapping lives in ``manifest.json``, which is
written only once every run in the case has been graded.
"""

import json
import os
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
JUDGE_GRADING = "judge_grading.json"
TIMING = "timing.json"
PACK_DIR = "evals"

_ITERATION = re.compile(rf"^{ITERATION_PREFIX}(\d+)$")
_CASE = re.compile(rf"^{CASE_PREFIX}(\d+)$")
_RUN = re.compile(rf"^{RUN_PREFIX}(\d+)$")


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


def existing_run_dirs(case: Path) -> list[Path]:
    found = [
        (int(match.group(1)), path)
        for path in case.glob(f"{RUN_PREFIX}*")
        if path.is_dir() and (match := _RUN.match(path.name))
    ]
    return [path for _, path in sorted(found)]


def assign_arms(configs: list[str], rng: Random) -> dict[str, str]:
    """Map run directory names to configurations.

    The caller supplies the generator, and it must not be seeded from anything a
    run can observe -- the case id in particular, which is in the case directory
    name that both runs can see.
    """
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
    skill_name: str | None = None,
) -> Sandbox:
    """Create a fresh working directory holding the case inputs and an empty outputs/.

    The staged skill copy sits beside the working directory rather than inside it,
    so under ``acceptEdits`` a run cannot write to the bundle it is being measured
    on. Its ``evals/`` directory is left behind: the pack holds every assertion
    string and the expected output, so staging it would hand the with-skill arm the
    answer key and inflate the one number the harness exists to produce.

    ``skill_name`` is required alongside a bundle and is the name the staged copy
    takes, because the bundle's own directory name gives the arm away -- an
    old-skill run would otherwise be staged under ``skill-snapshot``.
    """
    if skill_bundle is not None and not skill_name:
        raise WorkspaceError("staging a skill bundle needs an arm-independent skill_name")

    root = Path(tempfile.mkdtemp(prefix="skill-eval-"))
    cwd = root / "sandbox"
    (cwd / "outputs").mkdir(parents=True)

    for relative in files:
        if files_root is None:
            raise WorkspaceError("case declares input files but no root to copy them from")
        source = files_root / relative
        if not source.exists():
            raise WorkspaceError(f"input file not found: {source}")
        if not source.resolve().is_relative_to(files_root.resolve()):
            raise WorkspaceError(f"input file {relative!r} resolves outside {files_root}")
        destination = cwd / Path(relative).name
        if destination.exists():
            raise WorkspaceError(f"two input files would both land at {destination.name}")
        if source.is_dir():
            shutil.copytree(source, destination, symlinks=True)
        else:
            shutil.copy2(source, destination)

    skill_dir = None
    if skill_bundle is not None:
        skill_dir = root / "skill" / skill_name
        shutil.copytree(
            skill_bundle, skill_dir, symlinks=True, ignore=shutil.ignore_patterns(PACK_DIR)
        )

    return Sandbox(root=root, cwd=cwd, skill_dir=skill_dir)


def collect_outputs(sandbox: Sandbox, run_dir: Path) -> Path:
    """Copy the files a run produced into the run directory, symlinks excluded.

    Everything gathered here is read by the grader, so a link is not followed: a
    run that pointed ``outputs/answer.md`` at something outside its working
    directory would otherwise have that file's contents graded as its own output.
    """
    destination = run_dir / "outputs"
    destination.mkdir(parents=True, exist_ok=True)
    produced = sandbox.cwd / "outputs"
    if not produced.is_dir():
        return destination

    for parent, _, names in os.walk(produced, followlinks=False):
        for name in names:
            source = Path(parent) / name
            if source.is_symlink() or not source.is_file():
                continue
            target = destination / source.relative_to(produced)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return destination


def teardown(sandbox: Sandbox) -> None:
    shutil.rmtree(sandbox.root, ignore_errors=True)


def manifest_path(case: Path) -> Path:
    return case / MANIFEST


def write_manifest(case: Path, slug: str, arms: dict[str, str]) -> Path:
    """Record which run held which arm. Refuses to run ahead of the grading.

    The check reads the run directories on disk rather than the caller's ``arms``,
    so a caller that names only the runs it finished cannot satisfy it vacuously.
    """
    on_disk = {path.name for path in existing_run_dirs(case)}
    unnamed = sorted(on_disk - set(arms))
    if unnamed:
        raise WorkspaceError(
            f"{case.name}: {', '.join(unnamed)} present but not named in the arm assignment"
        )
    ungraded = sorted(name for name in on_disk if not _is_graded(case / name))
    if ungraded or not on_disk:
        missing = ", ".join(ungraded) or "no runs at all"
        raise WorkspaceError(f"{case.name}: refusing to write the manifest, {missing} not graded")

    path = manifest_path(case)
    path.write_text(json.dumps({"slug": slug, **arms}, indent=2) + "\n", encoding="utf-8")
    return path


def _is_graded(run_dir: Path) -> bool:
    path = run_dir / GRADING
    if not path.is_file():
        return False
    try:
        return "assertion_results" in json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False


def snapshot(skill_path: Path, workspace: Path) -> Path:
    destination = workspace / SNAPSHOT_DIR
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(skill_path, destination, symlinks=True)
    return destination


def snapshot_path(workspace: Path) -> Path:
    return workspace / SNAPSHOT_DIR
