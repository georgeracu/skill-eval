"""Workspace, iteration, and sandbox layout.

Directory names hide the arm from the operator: cases are ``eval-<id>`` and runs
are ``run-1`` / ``run-2``, so the mapping to a configuration exists only in
``manifest.json``, which is written once every run in the case has been graded.
A with-skill run can of course tell it has a skill; what it must not be able to
tell is whether that skill is the current one or the snapshot it is being
compared against, which is why staging normalises the name and the timestamps.
"""

import hashlib
import json
import os
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from random import Random

from . import SkillEvalError
from .evalpack import PACK_DIR, PACK_FILES_DIR

WORKSPACE_SUFFIX = "-workspace"
ITERATION_PREFIX = "iteration-"
CASE_PREFIX = "eval-"
RUN_PREFIX = "run-"
SNAPSHOT_DIR = "skill-snapshot"
BUNDLE_ROOT = "skill"
BUNDLE_COLLECTION = "skills"
MANIFEST = "manifest.json"
GRADING = "grading.json"
JUDGE_GRADING = "judge_grading.json"
TIMING = "timing.json"
NOTE = "note.json"

STAGED_MTIME = 946684800.0
"""2000-01-01Z. Staged bundles get one timestamp, because otherwise the current
skill carries newer mtimes than its snapshot and a run can stat its way to the arm."""

_ITERATION = re.compile(rf"^{ITERATION_PREFIX}(\d+)$")
_CASE = re.compile(rf"^{CASE_PREFIX}(\d+)$")
_RUN = re.compile(rf"^{RUN_PREFIX}(\d+)$")


class WorkspaceError(SkillEvalError):
    """The workspace cannot hold the artefacts the harness is about to write."""


def workspace_for(skill_path: Path, pack: Path | None = None) -> Path:
    """Beside the skill, or beside an external pack, so a pack kept out of the
    skill does not bring the workspace back into the skill's parent directory."""
    if pack is not None:
        return pack.parent / f"{pack.name}{WORKSPACE_SUFFIX}"
    return skill_path.parent / f"{skill_path.name}{WORKSPACE_SUFFIX}"


def ignore_self(workspace: Path) -> None:
    """Keep the workspace out of the target's version control.

    The workspace sits beside a skill that is usually in somebody's repository, and
    it fills with transcripts, token counts and cost figures. Relying on the user
    having a ``*-workspace/`` rule is relying on a rule that lives in this
    repository and does not travel with the harness.
    """
    marker = workspace / ".gitignore"
    if not marker.exists():
        marker.write_text("*\n", encoding="utf-8")


def iteration_dir(workspace: Path, number: int) -> Path:
    return workspace / f"{ITERATION_PREFIX}{number}"


def next_iteration(workspace: Path, results: Path | None = None) -> int:
    """One past the highest iteration in the workspace or among the committed results.

    The workspace is local and never committed, so a fresh clone, or a pack moved to a
    new place, starts with an empty one while the results already hold iterations;
    counting the workspace alone would number the next run 1 and overwrite them.
    """
    numbers = [
        int(match.group(1))
        for path in workspace.glob(f"{ITERATION_PREFIX}*")
        if path.is_dir() and (match := _ITERATION.match(path.name))
    ]
    if results is not None:
        numbers += [
            int(match.group(1))
            for path in results.glob(f"{ITERATION_PREFIX}*.md")
            if (match := _ITERATION.match(path.stem))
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


def existing_run_dirs(case: Path) -> list[Path]:
    found = [
        (int(match.group(1)), path)
        for path in case.glob(f"{RUN_PREFIX}*")
        if path.is_dir() and (match := _RUN.match(path.name))
    ]
    return [path for _, path in sorted(found)]


def is_run_name(name: str) -> bool:
    return _RUN.match(name) is not None


def run_index(name: str) -> int:
    """The number in a run directory name. ``run-10`` sorts after ``run-9``, which
    sorting the names as strings does not."""
    match = _RUN.match(name)
    if match is None:
        raise WorkspaceError(f"not a run directory name: {name!r}")
    return int(match.group(1))


def assign_arms(configs: list[str], rng: Random, runs: int = 1) -> dict[str, str]:
    """Map run directory names to configurations.

    The caller supplies the generator, and it must not be seeded from anything a
    run can observe -- the case id in particular, which is in the case directory
    name that both runs can see.

    With ``runs`` above one each configuration appears that many times, and the
    shuffle runs over the whole list rather than over the configurations, so a run's
    position says nothing about its arm however many there are.
    """
    if runs < 1:
        raise WorkspaceError(f"a case needs at least one run per arm, not {runs}")
    shuffled = list(configs) * runs
    rng.shuffle(shuffled)
    return {f"{RUN_PREFIX}{index}": config for index, config in enumerate(shuffled, start=1)}


def hash_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def hash_tree(root: Path) -> str:
    """Content-only hash of a directory tree: sorted relative paths, file bytes
    or link target, nothing else. Mtimes and permissions never enter it, so a
    checkout freshly cloned or freshly touched hashes the same as the one it was
    copied from. Excludes the pack directory at the tree's own root the same way
    staging does, since staging never sees it either -- hashing it in would make
    editing the eval pack read as a drift in the bundle it is meant to be
    independent of.

    A symlink is hashed by its own relative link target rather than dereferenced,
    because ``build_sandbox`` stages one with ``shutil.copytree(symlinks=True)``:
    the staged bundle carries the link, not whatever it happened to point at on
    the machine that ran ``iterate``, and hashing the target's content would both
    miss a repointed link and drift the same tree read from two checkouts whose
    link targets exist on different paths.
    """
    digest = hashlib.sha256()
    for relative in sorted(_tree_files(root)):
        path = root / relative
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        if path.is_symlink():
            digest.update(b"symlink:" + os.readlink(path).encode("utf-8"))
        else:
            digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _tree_files(root: Path) -> list[str]:
    """Every regular file and symlink under ``root``, relative and as a plain
    string. A symlinked directory is recorded as one entry, by its own path, and
    not descended into -- ``os.walk(followlinks=False)`` already does not recurse
    into it, matching a staged bundle, which carries it as a link rather than a
    walked tree."""
    ignore = _ignore_pack(root)
    found = []
    for parent, dirs, names in os.walk(root, followlinks=False):
        skip = ignore(parent, dirs + names)
        linked_dirs = [d for d in dirs if d not in skip and (Path(parent) / d).is_symlink()]
        for name in linked_dirs:
            found.append(str((Path(parent) / name).relative_to(root)))
        dirs[:] = [d for d in dirs if d not in skip and d not in linked_dirs]
        for name in names:
            if name in skip:
                continue
            path = Path(parent) / name
            if not path.is_symlink() and not path.is_file():
                continue
            found.append(str(path.relative_to(root)))
    return found


@dataclass(frozen=True)
class Sandbox:
    root: Path
    cwd: Path
    skill_dir: Path | None
    skill_root: Path | None = None
    staged: tuple[str, ...] = ()


def build_sandbox(
    files_root: Path | None = None,
    files: list[str] | tuple[str, ...] = (),
    skill_bundle: Path | None = None,
    skill_name: str | None = None,
    external_pack: bool = False,
) -> Sandbox:
    """Create a fresh working directory holding the case inputs and an empty outputs/.

    The staged skill copy sits beside the working directory rather than inside it,
    so under ``acceptEdits`` a run cannot write to the bundle it is being measured
    on. The bundle's top-level ``evals/`` is left behind, because the pack holds
    every assertion string and the expected output.

    ``skill_name`` is required alongside a bundle and is the name the staged copy
    takes, because the bundle's own directory name gives the arm away: an old-skill
    run would otherwise be staged under ``skill-snapshot``.

    The bundle lands one level down, at ``skill/skills/<name>``, so ``skill/`` is a
    collection root an adapter can put its own manifest in without writing anything
    into the skill being measured.
    """
    if skill_bundle is not None:
        _check_staged_name(skill_name)

    root = Path(tempfile.mkdtemp(prefix="skill-eval-"))
    try:
        cwd = root / "sandbox"
        (cwd / "outputs").mkdir(parents=True)

        staged = []
        for relative in files:
            if files_root is None:
                raise WorkspaceError("case declares input files but no root to copy them from")
            _stage_input(files_root, relative, cwd, external_pack)
            staged.append(Path(relative).name)

        skill_dir = skill_root = None
        if skill_bundle is not None:
            skill_root = root / BUNDLE_ROOT
            skill_dir = skill_root / BUNDLE_COLLECTION / skill_name
            skill_dir.parent.mkdir(parents=True)
            shutil.copytree(
                skill_bundle, skill_dir, symlinks=True, ignore=_ignore_pack(skill_bundle)
            )
            _prune_escaping_links(skill_dir, skill_dir)
            _normalise_times(skill_dir)
    except BaseException:
        shutil.rmtree(root, ignore_errors=True)
        raise

    return Sandbox(
        root=root, cwd=cwd, skill_dir=skill_dir, skill_root=skill_root, staged=tuple(staged)
    )


def _check_staged_name(skill_name: str | None) -> None:
    """The staged name is visible to the run, through the plugin manifest among other
    routes, so it has to be the same string whichever arm is being staged."""
    if not skill_name:
        raise WorkspaceError("staging a skill bundle needs an arm-independent skill_name")
    if skill_name == SNAPSHOT_DIR:
        raise WorkspaceError(
            f"{SNAPSHOT_DIR!r} names the baseline copy rather than the skill, so staging "
            "under it would hand the run its arm"
        )
    if Path(skill_name).name != skill_name or skill_name in (".", ".."):
        raise WorkspaceError(f"staged skill name {skill_name!r} must be a plain directory name")


def _stage_input(files_root: Path, relative: str, cwd: Path, external_pack: bool = False) -> None:
    source = files_root / relative
    if not source.exists():
        raise WorkspaceError(f"input file not found: {relative}")
    resolved_root = files_root.resolve()
    if not source.resolve().is_relative_to(resolved_root):
        raise WorkspaceError(f"input file {relative!r} resolves outside the skill directory")
    if external_pack and Path(relative).parts[:1] != (PACK_FILES_DIR,):
        raise WorkspaceError(
            f"input file {relative!r} is in the pack outside {PACK_FILES_DIR}/ and cannot be staged"
        )
    if (
        not external_pack
        and Path(relative).parts[:1] == (PACK_DIR,)
        and Path(relative).parts[1:2] != (PACK_FILES_DIR,)
    ):
        raise WorkspaceError(f"input file {relative!r} is inside the pack and cannot be staged")

    destination = cwd / Path(relative).name
    if destination.exists():
        raise WorkspaceError(f"two input files would both land at {destination.name}")
    if source.is_dir():
        shutil.copytree(source, destination, symlinks=True)
        _prune_escaping_links(destination, destination)
    else:
        shutil.copy2(source, destination)


def _ignore_pack(bundle: Path):
    """Drop the pack directory at the bundle root only.

    ``shutil.ignore_patterns`` matches every entry of that name at every depth, so
    it would also strip an unrelated nested ``evals/`` and measure the with-skill
    arm on a mutilated copy of the skill.
    """
    root = str(bundle)

    def ignore(directory: str, names: list[str]) -> set[str]:
        if os.path.abspath(directory) != os.path.abspath(root):
            return set()
        return {name for name in names if name == PACK_DIR and (Path(directory) / name).is_dir()}

    return ignore


def _prune_escaping_links(tree: Path, boundary: Path) -> None:
    """Remove staged symlinks that resolve outside the tree they were copied from.

    Preserving links rather than dereferencing them stops the harness pulling
    outside content in, but the link itself is still live for the run that reads
    it -- which is how the pack came back through a bundle that excluded it.
    """
    limit = boundary.resolve()
    for parent, dirs, names in os.walk(tree, followlinks=False):
        for name in list(dirs) + names:
            path = Path(parent) / name
            if not path.is_symlink():
                continue
            try:
                escapes = not path.resolve().is_relative_to(limit)
            except OSError:
                escapes = True
            if escapes:
                path.unlink()
                if name in dirs:
                    dirs.remove(name)


def _normalise_times(tree: Path) -> None:
    for parent, dirs, names in os.walk(tree, followlinks=False):
        for name in list(dirs) + names + [""]:
            path = Path(parent) / name if name else Path(parent)
            if path.is_symlink():
                continue
            os.utime(path, (STAGED_MTIME, STAGED_MTIME))


@dataclass(frozen=True)
class Collected:
    destination: Path
    state: str
    uncollected: list[str]


def collect_outputs(sandbox: Sandbox, run_dir: Path) -> Collected:
    """Copy the files a run produced into the run directory.

    Everything gathered here is graded, so nothing that borrows another file's
    contents is taken: not a symlink, not a replaced ``outputs/`` directory, and not
    a hardlink, which has no marker of its own beyond a raised link count. What is
    refused is named rather than dropped -- a run whose whole output was skipped and
    a run that produced nothing are otherwise the same empty directory.
    """
    destination = run_dir / "outputs"
    destination.mkdir(parents=True, exist_ok=True)
    produced = sandbox.cwd / "outputs"
    if produced.is_symlink():
        return Collected(destination, "replaced by a symlink", [])
    if not produced.exists():
        return Collected(destination, "missing", [])
    if not produced.is_dir():
        return Collected(destination, "replaced by a file", [])

    uncollected = []
    for parent, dirs, names in os.walk(produced, followlinks=False):
        linked = [d for d in dirs if (Path(parent) / d).is_symlink()]
        for name in linked:
            uncollected.append(str((Path(parent) / name).relative_to(produced)) + "/")
        dirs[:] = [d for d in dirs if d not in linked]
        for name in names:
            source = Path(parent) / name
            relative = str(source.relative_to(produced))
            if source.is_symlink() or not source.is_file() or source.stat().st_nlink > 1:
                uncollected.append(relative)
                continue
            target = destination / source.relative_to(produced)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
    return Collected(destination, "directory", sorted(uncollected))


def stray_files(sandbox: Sandbox) -> list[str]:
    """Name what a run left outside ``outputs/``.

    Only ``outputs/`` is collected and graded, so a run that writes beside it has
    produced nothing as far as the benchmark can see. That is a real result, but it
    is not the same result as a run that produced nothing at all, and the two are
    indistinguishable unless the difference is written down.
    """
    known = {"outputs", *sandbox.staged}
    return sorted(path.name for path in sandbox.cwd.iterdir() if path.name not in known)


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
    ungraded = sorted(name for name in on_disk if not is_graded(case / name))
    if ungraded or not on_disk:
        missing = ", ".join(ungraded) or "no runs at all"
        raise WorkspaceError(f"{case.name}: refusing to write the manifest, {missing} not graded")

    path = manifest_path(case)
    path.write_text(json.dumps({"slug": slug, **arms}, indent=2) + "\n", encoding="utf-8")
    return path


def is_graded(run_dir: Path) -> bool:
    path = run_dir / GRADING
    if not path.is_file():
        return False
    try:
        grading = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return isinstance(grading, dict) and isinstance(grading.get("assertion_results"), list)


def is_judged(run_dir: Path) -> bool:
    """Whether this run holds a verdict from a judging call that could be read.

    Written by both runs of a pair at once, so a pair whose judging call failed
    leaves neither side with one -- checking a run's own file is checking its pair.
    """
    path = run_dir / JUDGE_GRADING
    if not path.is_file():
        return False
    try:
        grading = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return False
    return isinstance(grading, dict) and isinstance(grading.get("assertion_results"), list)


def record_note(iteration: Path, note: str | None) -> None:
    """The operator's hypothesis for this iteration, when they gave one.

    A separate small file rather than a field on ``iteration.json``, so it carries
    none of that file's mint-once-refuse-drift discipline: the note describes what
    is being tested, not a correctness invariant, and the operator may want to add
    or correct it on a later call for the same iteration.
    """
    if note is None:
        return
    (iteration / NOTE).write_text(json.dumps({"note": note}, indent=2) + "\n", encoding="utf-8")


def read_note(iteration: Path) -> str | None:
    path = iteration / NOTE
    if not path.is_file():
        return None
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    note = parsed.get("note") if isinstance(parsed, dict) else None
    return note if isinstance(note, str) and note.strip() else None


def snapshot(skill_path: Path, workspace: Path) -> Path:
    destination = workspace / SNAPSHOT_DIR
    try:
        if destination.is_symlink() or destination.is_file():
            destination.unlink()
        elif destination.is_dir():
            shutil.rmtree(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(skill_path, destination, symlinks=True)
    except OSError as exc:
        raise WorkspaceError(f"cannot write the snapshot at {destination}: {exc}") from exc
    return destination


def snapshot_path(workspace: Path) -> Path:
    return workspace / SNAPSHOT_DIR


def manifest_slug(manifest: dict, case_dir: Path) -> str:
    """The case's slug as recorded in its manifest, or the directory name when the
    manifest does not carry a usable one.

    The manifest is read back off disk rather than trusted the way a freshly
    validated pack is, so a non-string or blank value here falls back rather than
    propagating.
    """
    slug = manifest.get("slug")
    return slug if isinstance(slug, str) and slug.strip() else case_dir.name
