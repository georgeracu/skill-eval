"""Resolve a target skill, its workspace, and the state of its eval pack."""

import os
from dataclasses import asdict, dataclass
from pathlib import Path

from . import SkillEvalError, evalpack, workspace


class PreflightError(SkillEvalError):
    """The target is not something the harness will evaluate."""


@dataclass(frozen=True)
class Preflight:
    skill_path: str
    skill_name: str
    workspace: str
    workspace_created: bool
    next_iteration: int
    pack_present: bool
    pack_valid: bool
    pack_cases: int | None
    pack_error: str | None
    snapshot_present: bool
    ambient_skill_conflict: bool

    def as_dict(self) -> dict:
        return asdict(self)


def resolve_skill(target: Path) -> Path:
    skill = Path(target).expanduser().resolve()
    if not skill.is_dir():
        raise PreflightError(f"not a directory: {skill}")
    if skill == Path(skill.anchor) or skill == Path.home().resolve():
        raise PreflightError(f"refusing to treat {skill} as a skill directory")
    if not (skill / "SKILL.md").is_file():
        raise PreflightError(f"no SKILL.md at the root of {skill}")
    return skill


INSTALLED_SKILLS = Path(".claude") / "skills"


def ambient_conflict(skill_name: str) -> bool:
    """Whether a skill of this name is installed for the user.

    Runs inherit the operator's home, so an installed skill of the same name is in
    front of both arms and the baseline is no longer a baseline: the harness ends up
    comparing the skill with itself and reporting no effect, which is exactly what a
    worthless skill looks like.
    """
    return (Path.home() / INSTALLED_SKILLS / skill_name).exists()


def run(target: Path) -> Preflight:
    skill = resolve_skill(target)
    space = workspace.workspace_for(skill)
    created = not space.exists()
    if created:
        try:
            space.mkdir(parents=True)
        except OSError as exc:
            raise PreflightError(f"cannot create the workspace {space}: {exc}") from exc
    if not space.is_dir():
        raise PreflightError(f"workspace is not a directory: {space}")
    if not os.access(space, os.W_OK):
        raise PreflightError(f"workspace is not writable: {space}")
    workspace.ignore_self(space)

    path = evalpack.pack_path(skill)
    cases = None
    error = None
    if path.is_file():
        try:
            cases = len(evalpack.load(path)["evals"])
        except evalpack.EvalPackError as exc:
            error = str(exc)

    return Preflight(
        skill_path=str(skill),
        skill_name=skill.name,
        workspace=str(space),
        workspace_created=created,
        next_iteration=workspace.next_iteration(space),
        pack_present=path.is_file(),
        pack_valid=cases is not None,
        pack_cases=cases,
        pack_error=error,
        snapshot_present=workspace.snapshot_path(space).is_dir(),
        ambient_skill_conflict=ambient_conflict(skill.name),
    )
