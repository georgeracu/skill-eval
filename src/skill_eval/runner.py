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

from . import _reason, workspace
from .adapters import DEFAULT_TIMEOUT, Adapter, AdapterError, RunResult, RunSpec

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
    external_pack: bool = False,
    settings: Path | None = None,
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
            external_pack=external_pack,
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
            settings=settings,
        )
        try:
            result = adapter.run(spec)
        except AdapterError:
            # The runtime itself cannot be reached -- a missing binary, most often --
            # and every other run in the iteration would fail the identical way. Letting
            # it escape stops the iteration grinding through every remaining case×arm×run
            # to record the same unreachable-runtime failure and publish a benchmark of
            # nothing.
            raise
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


def compose_prompt(case: dict) -> str:
    return f"{case['prompt']}\n\n{OUTPUT_INSTRUCTION}"


def _record(
    run_dir: Path,
    sandbox: workspace.Sandbox | None,
    result: RunResult,
) -> RunRecord:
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

    failure = result.failure or _denied_and_empty_handed(result, run_dir)
    record["failure"] = failure

    timing = run_dir / workspace.TIMING
    timing.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return RunRecord(run_dir=run_dir, result=result, failure=failure)


def _denied_and_empty_handed(result: RunResult, run_dir: Path) -> str | None:
    """Whether a tool denial is what stopped this run.

    A denial on its own is not: runs are spawned under a permission mode that refuses
    the shell, so a model that reaches for it once and then does the work another way
    is denied a tool and still delivers everything the case asked for. Failing those
    runs threw away a third of the calibration sample, and a case is dropped whole when
    either arm fails, so the cost falls on the measurement rather than on the arm that
    reached for the shell.

    What does establish it is coming back empty-handed: no answer and nothing written.
    Anything less than that is gradeable and is graded, including a run that produced
    some of the files a case named and not the others -- a partial delivery is a result,
    and degrading it would delete the case from both arms rather than score the miss.

    The limit is a case that names no files and whose run was denied a tool: prose
    asking for permission is text, so the run is graded and will fail on its merits.
    The denial is on the record in ``timing.json`` for whoever reads the case back.
    """
    tools = result.denied_tools
    if not tools:
        return None
    outputs = run_dir / "outputs"
    produced = outputs.is_dir() and any(path.is_file() for path in outputs.rglob("*"))
    if result.text.strip() or produced:
        return None
    return f"permission denied, with nothing to grade: {', '.join(tools)}"
