"""Run one case in one sandbox and record what came back.

Nothing here knows which arm a run is. The caller decides what to stage and where
to write; the runner takes a case, a destination and an adapter, and always leaves
the same three artefacts behind -- ``transcript.md``, ``outputs/`` and
``timing.json`` -- whether the run succeeded, timed out, exited non-zero, or was
denied a tool it needed. A failure is written down rather than raised, because a
failed run is a fact about the iteration and an exception is the end of it.
"""

import json
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import workspace
from .adapters import DEFAULT_TIMEOUT, Adapter, RunResult, RunSpec

TRANSCRIPT = "transcript.md"
RUNTIME_LOG = "runtime.log"

OUTPUT_INSTRUCTION = (
    "Save any files you produce in the ./outputs/ directory of the working directory."
)
"""Appended to every prompt, identically in both arms.

Only ``outputs/`` is collected, and ``expected_files`` are named relative to it, so a
run that is not told the convention is measured partly on whether it guessed the
harness's directory layout. Observed: a baseline run wrote its file to the working
directory and scored as having produced nothing.
"""


@dataclass(frozen=True)
class RunRecord:
    run_dir: Path
    result: RunResult
    failure: str | None

    @property
    def ok(self) -> bool:
        return self.failure is None


def execute(
    adapter: Adapter,
    case: dict,
    run_dir: Path,
    *,
    model: str,
    files_root: Path | None = None,
    skill_bundle: Path | None = None,
    skill_name: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT,
) -> RunRecord:
    """Spawn one run and write its artefacts under ``run_dir``.

    ``skill_bundle`` is the copy to stage and ``skill_name`` the arm-independent
    name it is staged under, so the same call serves the current skill and the
    snapshot it is being compared against.
    """
    _clear(run_dir)
    try:
        sandbox = workspace.build_sandbox(
            files_root=files_root,
            files=case.get("files") or (),
            skill_bundle=skill_bundle,
            skill_name=skill_name,
        )
    except Exception as exc:
        return _record(run_dir, None, RunResult(failure=f"sandbox: {_reason(exc)}"))

    try:
        spec = RunSpec(
            prompt=compose_prompt(case),
            cwd=sandbox.cwd,
            model=model,
            timeout_seconds=timeout_seconds,
            skill_dir=sandbox.skill_dir,
            skill_root=sandbox.skill_root,
        )
        try:
            result = adapter.run(spec)
        except Exception as exc:
            result = RunResult(failure=f"adapter: {_reason(exc)}")
        try:
            return _record(run_dir, sandbox, result)
        except Exception as exc:
            return _record(run_dir, None, RunResult(failure=f"recording: {_reason(exc)}"))
    finally:
        workspace.teardown(sandbox)


def _clear(run_dir: Path) -> None:
    """Start from an empty directory.

    A re-run into a directory that still holds the previous attempt is graded on
    whatever survived: the old ``outputs/`` satisfies the assertions, and the old
    ``grading.json`` satisfies the manifest gate that exists to stop a case being
    named before it was graded.
    """
    if run_dir.is_symlink() or run_dir.is_file():
        run_dir.unlink()
    elif run_dir.is_dir():
        shutil.rmtree(run_dir)
    run_dir.mkdir(parents=True)


def _reason(exc: Exception) -> str:
    """Name the exception type as well as its message.

    Everything a case can do to itself is written down rather than raised, so a bug
    in the harness would otherwise be indistinguishable from a run that misbehaved.
    """
    from . import SkillEvalError

    return str(exc) if isinstance(exc, SkillEvalError) else f"{type(exc).__name__}: {exc}"


def compose_prompt(case: dict) -> str:
    return f"{case['prompt']}\n\n{OUTPUT_INSTRUCTION}"


def _record(run_dir: Path, sandbox: workspace.Sandbox | None, result: RunResult) -> RunRecord:
    """Write the run down. The transcript is the model's text and nothing else:
    a header naming the model or the staging would put a configuration label in a
    file the grader searches and the judge reads, and so would the runtime's own
    output, which only the skill arms can provoke because only they pass
    ``--plugin-dir``. Runtime output goes to ``runtime.log``, which nothing grades.

    ``runtime.log`` is written whether or not there is anything in it. Writing it
    only when the runtime said something made the file's presence the signal: the
    arm carrying a skill is the one that can provoke a complaint about
    ``--plugin-dir``, so the operator could read the arm off a directory listing
    before any manifest existed.
    """
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / TRANSCRIPT).write_text(result.text, encoding="utf-8")
    (run_dir / RUNTIME_LOG).write_text(
        f"{result.diagnostics}\n{result.stderr}".strip() + "\n", encoding="utf-8"
    )

    record = result.timing()
    if sandbox is None:
        (run_dir / "outputs").mkdir(exist_ok=True)
        record["outputs"] = "no sandbox was built"
        record["uncollected"] = []
        record["stray_files"] = []
    else:
        collected = workspace.collect_outputs(sandbox, run_dir)
        record["outputs"] = collected.state
        record["uncollected"] = collected.uncollected
        record["stray_files"] = workspace.stray_files(sandbox)

    timing = run_dir / workspace.TIMING
    timing.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return RunRecord(run_dir=run_dir, result=result, failure=result.failure)
