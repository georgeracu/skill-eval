"""Command line surface: five verbs and a health check."""

import argparse
import json
import shutil
import sys
import threading
from pathlib import Path

from . import (
    SkillEvalError,
    __version__,
    adapters,
    evalpack,
    iterate,
    preflight,
    workspace,
)

FEEDBACK = "feedback.json"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="skill-eval")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", metavar="command")

    flight = commands.add_parser(
        "preflight", help="report the skill, its workspace, and its eval pack as JSON"
    )
    flight.add_argument("skill_path", type=Path)
    _pack_option(flight)
    flight.set_defaults(handler=_preflight)

    check = commands.add_parser("validate", help="schema-check a skill's eval pack")
    check.add_argument("skill_path", type=Path)
    _pack_option(check)
    check.set_defaults(handler=_validate)

    loop = commands.add_parser(
        "iterate", help="run every case in both arms, grade, judge, and publish the numbers"
    )
    loop.add_argument("--skill", dest="skill_path", required=True, type=Path)
    _pack_option(loop)
    loop.add_argument("--iteration", type=int, help="default: the next unused number")
    loop.add_argument("--baseline", choices=iterate.BASELINES, default="none")
    loop.add_argument(
        "--runs",
        type=int,
        default=1,
        help=(
            "how many times each arm runs each case (default: 1). Above one, an arm's "
            "score is pooled over its runs and costs that many times the tokens"
        ),
    )
    loop.add_argument(
        "--parallel",
        type=int,
        default=1,
        help=(
            "how many of a case's runs to execute at once (default: 1, sequential); "
            "the case loop and the judge loop stay sequential either way, and judge "
            "calls never parallelise. time_seconds comparisons only hold within one "
            "--parallel setting"
        ),
    )
    loop.add_argument(
        "--adapter",
        default=adapters.DEFAULT_ADAPTER,
        help="the runtime that runs the arms (default: claude_code, the only calibrated "
        "adapter; pi is experimental and its numbers are not comparable with anything)",
    )
    loop.add_argument(
        "--bare",
        action="store_true",
        help="run both arms with no user-level context reaching them, which is the way "
        "out of an ambient skill conflict; needs an API key, because bare mode never "
        "reads OAuth or the keychain",
    )
    loop.add_argument(
        "--model",
        required=True,
        help="the model both arms run on; required, because a run that inherits the "
        "ambient one cannot be reproduced",
    )
    loop.add_argument("--judge-model", dest="judge_model", help="default: --model")
    loop.add_argument(
        "--judge-adapter",
        dest="judge_adapter",
        help="the runtime that grades, when it should not be the one that runs "
        "(default: --adapter). Holding the judge fixed is what makes two runners "
        "comparable at all",
    )
    loop.add_argument("--timeout", type=float, default=adapters.DEFAULT_TIMEOUT)
    loop.add_argument(
        "--judge-timeout",
        dest="judge_timeout",
        type=float,
        default=adapters.DEFAULT_JUDGE_TIMEOUT,
        help=(
            "how long one judging call may run (default: "
            f"{adapters.DEFAULT_JUDGE_TIMEOUT:g}s); separate from --timeout so a hung "
            "judge call does not hold the pipeline for a run-sized budget"
        ),
    )
    loop.add_argument("--seed", help="reproduce an earlier iteration's arm and label draws")
    loop.add_argument(
        "--note",
        help="what this iteration is testing, in your own words; recorded and rendered "
        "in the results file when given",
    )
    loop.add_argument(
        "--allow-input-drift",
        dest="allow_input_drift",
        action="store_true",
        help="permit resuming an iteration whose eval pack, skill bundle or snapshot has "
        "changed since it started; the drift is named in the refusal and, with this flag, "
        "recorded in provenance instead",
    )
    loop.add_argument(
        "--preflight-probe",
        dest="preflight_probe",
        action="store_true",
        help="spend one small run confirming --model is reachable before anything else is "
        "spawned; refuses to start on a failed probe rather than spending on the cases",
    )
    loop.set_defaults(handler=_iterate)

    snap = commands.add_parser(
        "snapshot", help="copy the skill into its workspace as the next iteration's baseline"
    )
    snap.add_argument("--skill", dest="skill_path", required=True, type=Path)
    _pack_option(snap)
    snap.set_defaults(handler=_snapshot)

    note = commands.add_parser("feedback", help="record the user's notes on an iteration verbatim")
    note.add_argument("--skill", dest="skill_path", required=True, type=Path)
    _pack_option(note)
    note.add_argument("--iteration", type=int, required=True)
    note.set_defaults(handler=_feedback)

    health = commands.add_parser("doctor", help="check the runtime the runs will go through")
    health.add_argument(
        "--adapter",
        default=adapters.DEFAULT_ADAPTER,
        help="the runtime to check (default: claude_code, the only calibrated adapter; "
        "pi is experimental)",
    )
    health.add_argument(
        "--model",
        help="also spend one very small run on this model to confirm the response shape",
    )
    health.add_argument(
        "--bare",
        action="store_true",
        help="check the isolated mode, which keeps user-level context out of a run "
        "but needs an API key because it never reads OAuth or the keychain",
    )
    health.set_defaults(handler=_doctor)

    return parser


def _pack_option(command: argparse.ArgumentParser) -> None:
    command.add_argument(
        "--pack",
        type=Path,
        help="the eval pack directory, holding evals.json, files/ and results/, when it "
        "lives outside the skill (default: <skill>/evals); input files are then "
        "relative to the pack and the workspace sits beside it",
    )


def _preflight(args: argparse.Namespace) -> int:
    print(json.dumps(preflight.run(args.skill_path, args.pack).as_dict(), indent=2))
    return 0


def _validate(args: argparse.Namespace) -> int:
    skill = preflight.resolve_skill(args.skill_path)
    directory = evalpack.pack_dir(skill, args.pack)
    path = directory / "evals.json"
    pack = evalpack.load(path, evalpack.is_external(skill, directory))
    print(f"{path}: {len(pack['evals'])} case(s), schema ok")
    return 0


def _iterate(args: argparse.Namespace) -> int:
    flight = preflight.run(args.skill_path, args.pack)
    if flight.ambient_skill_conflict:
        where = "; ".join(flight.ambient_skill_installs)
        print(
            f"warning: a skill named {flight.skill_name} is installed for this user, so the "
            f"baseline arm has it too and the delta will read as no effect: {where}",
            file=sys.stderr,
        )
    pack = evalpack.load(Path(flight.pack_dir) / "evals.json", flight.pack_external)
    outcome = iterate.run_iteration(
        skill=Path(flight.skill_path),
        workspace_dir=Path(flight.workspace),
        pack_dir=flight.external_pack(),
        pack=pack,
        adapter=_adapter(args),
        judge_adapter=_judge_adapter(args),
        model=args.model,
        judge_model=args.judge_model,
        iteration=args.iteration,
        baseline=args.baseline,
        runs=args.runs,
        seed=args.seed,
        timeout_seconds=args.timeout,
        judge_timeout_seconds=args.judge_timeout,
        note=args.note,
        allow_input_drift=args.allow_input_drift,
        progress=_stderr_progress(),
        parallel=args.parallel,
        preflight_probe=args.preflight_probe,
        resume_command=_resume_command(args),
    )
    print(json.dumps({
        "iteration": outcome.iteration_dir.name,
        "results": str(outcome.results_path),
        "summary": str(outcome.summary_path),
        "benchmark": str(outcome.iteration_dir / "benchmark.json"),
        "run_summary": outcome.benchmark["run_summary"],
        "cases_degraded": outcome.degraded,
        "judge_failures": outcome.judge_failures,
        "cases_skipped": outcome.skipped,
        "cases_inconclusive": outcome.benchmark.get("cases_inconclusive", []),
    }, indent=2))
    if "resume" in outcome.benchmark:
        _print_resume(outcome.benchmark["resume"])
    return 0


def _resume_command(args: argparse.Namespace) -> list[str]:
    """Paths stay as typed: a resolved one would put the operator's home directory
    into a committed results file."""
    words = ["skill-eval", "iterate", "--skill", str(args.skill_path)]
    if args.pack is not None:
        words += ["--pack", str(args.pack)]
    words += [
        "--model", args.model,
        "--adapter", args.adapter,
        "--baseline", args.baseline,
        "--runs", str(args.runs),
        "--parallel", str(args.parallel),
        "--timeout", f"{args.timeout:g}",
        "--judge-timeout", f"{args.judge_timeout:g}",
    ]
    if args.judge_model:
        words += ["--judge-model", args.judge_model]
    if args.judge_adapter:
        words += ["--judge-adapter", args.judge_adapter]
    if args.bare:
        words.append("--bare")
    return words


def _print_resume(command: str) -> None:
    print(
        f"resume with: {command}\n(refused once the skill, the eval pack, the snapshot or "
        "the runner settings change)",
        file=sys.stderr,
    )


def _snapshot(args: argparse.Namespace) -> int:
    result = preflight.run(args.skill_path, args.pack)
    destination = workspace.snapshot(Path(result.skill_path), Path(result.workspace))
    print(f"snapshot written to {destination}")
    return 0


def _feedback(args: argparse.Namespace) -> int:
    """Write the user's notes down as they were written.

    Verbatim rather than parsed: the notes are the one input to the loop that the
    harness has no schema for, and summarising them here would put the harness's
    reading of the iteration where the user's belongs.
    """
    result = preflight.run(args.skill_path, args.pack)
    iteration_dir = workspace.iteration_dir(Path(result.workspace), args.iteration)
    if not iteration_dir.is_dir():
        raise SkillEvalError(f"no such iteration: {iteration_dir}")
    notes = sys.stdin.read()
    if not notes.strip():
        raise SkillEvalError("no notes on stdin; refusing to write an empty feedback file")
    path = iteration_dir / FEEDBACK
    if path.exists():
        raise SkillEvalError(f"{path} already holds notes on this iteration; move it aside first")
    payload = {"iteration": iteration_dir.name, "notes": notes}
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"feedback written to {path}")
    return 0


def _adapter(args: argparse.Namespace):
    options = {"bare": True} if args.bare else {}
    return adapters.get(args.adapter, **options)


def _judge_adapter(args: argparse.Namespace):
    """``None`` when the judge should run where the runner does -- ``iterate`` then
    reuses the runner's own adapter instance, ``--bare`` and all, since there is only
    the one to reuse. A judge named distinct from ``--adapter`` is built fresh and
    without ``--bare``: that flag describes what the measured runs inherit, and a
    judge built here is never one of them."""
    named = getattr(args, "judge_adapter", None)
    if not named or named == args.adapter:
        return None
    return adapters.get(named)


def _doctor(args: argparse.Namespace) -> int:
    adapter = _adapter(args)
    health = adapter.check(model=args.model)
    health = adapters.Health(adapter=health.adapter, checks=[_harness(), *health.checks])
    print(json.dumps(health.as_dict(), indent=2))
    return 0 if health.ok else 1


def _stderr_progress():
    """One line per call, on stderr, never interleaved with another.

    stdout stays pure JSON, printed once at the end; a lock is needed because the
    calls this feeds may come from more than one thread at once once cases can run
    their arms in parallel, and one write per line is what keeps two lines from
    landing merged into one.
    """
    lock = threading.Lock()

    def emit(line: str) -> None:
        with lock:
            print(line, file=sys.stderr)

    return emit


def _harness() -> adapters.Check:
    """Informational on purpose: run from a checkout, the harness is reachable by
    path alone, and failing doctor over the name would fail a working setup."""
    found = shutil.which("skill-eval")
    if found is None:
        return adapters.Check(
            "harness",
            True,
            "skill-eval is not reachable by name; the plugin's bin/ joins PATH only "
            "while the plugin is enabled",
        )
    home = str(Path.home())
    shown = "~" + found[len(home):] if found.startswith(home) else found
    return adapters.Check("harness", True, f"skill-eval resolves to {shown}")


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 1
    try:
        return args.handler(args)
    except SkillEvalError as exc:
        print(f"error: {exc}", file=sys.stderr)
        if exc.resume:
            _print_resume(exc.resume)
        return 2
