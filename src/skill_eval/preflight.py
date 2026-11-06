"""Resolve a target skill, its workspace, and the state of its eval pack."""

import json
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
    ambient_skill_installs: list[str]
    pack_dir: str
    pack_external: bool

    def external_pack(self) -> Path | None:
        return Path(self.pack_dir) if self.pack_external else None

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
INSTALLED_PLUGINS = Path(".claude") / "plugins" / "installed_plugins.json"


def plugin_skill_roots() -> list[Path]:
    """The skills directory of every plugin installed for this user.

    The manifest is the only record of what is actually installed: the plugin cache
    keeps versions that were installed once and superseded, and the marketplace
    checkout holds plugins that were never installed at all. Scope is not read --
    a project-scoped plugin still reaches a run whose directory sits under that
    project, and a warning the operator can dismiss costs less than a measurement
    that was invalid and said nothing.
    """
    try:
        manifest = json.loads((Path.home() / INSTALLED_PLUGINS).read_text())
    except (OSError, ValueError):
        return []
    plugins = manifest.get("plugins") if isinstance(manifest, dict) else None
    roots = []
    for records in plugins.values() if isinstance(plugins, dict) else []:
        for record in records if isinstance(records, list) else []:
            install = record.get("installPath") if isinstance(record, dict) else None
            if isinstance(install, str) and install:
                roots.append(Path(install).expanduser() / "skills")
    return roots


def ambient_installs(skill_name: str) -> list[Path]:
    """Everywhere a skill of this name is installed for the user.

    Runs inherit the operator's home, so an installed skill of the same name is in
    front of both arms and the baseline is no longer a baseline: the harness ends up
    comparing the skill with itself and reporting no effect, which is exactly what a
    worthless skill looks like. A skill installed as part of a plugin does this too,
    and lives nowhere near ``~/.claude/skills``.
    """
    candidates = [Path.home() / INSTALLED_SKILLS, *plugin_skill_roots()]
    found = [root / skill_name for root in candidates]
    return [path for path in found if path.exists()]


def run(target: Path, pack: Path | None = None) -> Preflight:
    skill = resolve_skill(target)
    directory = evalpack.pack_dir(skill, pack)
    external = evalpack.is_external(skill, directory)
    space = workspace.workspace_for(skill, directory if external else None)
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

    installs = ambient_installs(skill.name)
    path = directory / "evals.json"
    cases = None
    error = None
    if path.is_file():
        try:
            cases = len(evalpack.load(path, external)["evals"])
        except evalpack.EvalPackError as exc:
            error = str(exc)

    return Preflight(
        skill_path=str(skill),
        skill_name=skill.name,
        workspace=str(space),
        workspace_created=created,
        next_iteration=workspace.next_iteration(space, directory / "results"),
        pack_present=path.is_file(),
        pack_valid=cases is not None,
        pack_cases=cases,
        pack_error=error,
        snapshot_present=workspace.snapshot_path(space).is_dir(),
        ambient_skill_conflict=bool(installs),
        ambient_skill_installs=[str(path) for path in installs],
        pack_dir=str(directory),
        pack_external=external,
    )
