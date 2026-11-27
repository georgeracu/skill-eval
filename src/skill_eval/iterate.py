"""Run every case in a pack, both arms, and publish the numbers.

One call rather than four, because intermediate state is the only thing the
operator could observe and there is nothing to observe if it never exists. Within a
case the order is fixed: build and spawn both runs, grade them mechanically, judge
them blind, and only then write the manifest that says which run was which. Whether
each run loaded the skill is read after the manifest, because the value differs by
arm and the run directory must not say which arm a run was before then.

Two generators, drawn from one seed. One assigns the arms, the other orders the
judge's labels. The separation is not what makes the label independent of the arm --
consecutive draws from a single generator are not correlated either -- it is what
keeps the two decisions from being wired together by a later change. Independence is
held by tests over this module, not by the arrangement.

**Operator blindness here is procedural, not cryptographic.** The seed determines
the arm assignment and is persisted so a resumed iteration can publish a seed that
reproduces it, so anyone who reads the workspace mid-run can compute the mapping --
as they could from the token counts, which are arm-correlated by construction. What
the harness guarantees is that it does not tell you: the mapping is not written, not
printed and not derivable from any name until every verdict is in.
"""

import json
import secrets
import shlex
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from random import Random

from . import (
    SkillEvalError,
    benchmark,
    evalpack,
    grade,
    judge,
    provenance,
    report,
    runner,
    workspace,
)
from .adapters import DEFAULT_JUDGE_TIMEOUT, DEFAULT_TIMEOUT, Adapter

BASELINES = ("none", "snapshot")
BASELINE_CONFIG = {"none": "without_skill", "snapshot": "old_skill"}
TREATMENT = "with_skill"
STATE = "iteration.json"

Progress = Callable[[str], None]


def _silent(line: str) -> None:
    pass


class IterateError(SkillEvalError):
    """The iteration cannot start on the terms it was asked for."""


class JudgeOutage(IterateError):
    """Judging failed the same transient way for several pairs in a row."""


ABORT_AFTER = 3


@dataclass
class FailureStreak:
    """Consecutive pairs, across cases, whose judging failed the same transient way
    after its retries. Held by ``run_iteration`` rather than per case, so an iteration
    of one pair a case can still reach the limit (#42)."""

    reason: str | None = None
    count: int = 0

    def record(self, failure: str | None) -> None:
        if not judge.transient(failure):
            self.reason, self.count = None, 0
            return
        self.count = self.count + 1 if failure == self.reason else 1
        self.reason = failure
        if self.count >= ABORT_AFTER:
            raise JudgeOutage(
                f"judging failed {self.count} pairs in a row with {failure!r} after "
                f"{judge.RETRIES} retries each; stopping rather than failing every pair left"
            )


@dataclass(frozen=True)
class Outcome:
    iteration_dir: Path
    results_path: Path
    benchmark: dict
    summary_path: Path | None = None
    degraded: list[str] = field(default_factory=list)
    judge_failures: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def streams(seed: str) -> tuple[Random, Random]:
    return Random(f"{seed}:arms"), Random(f"{seed}:labels")


def case_slug(case: dict) -> str:
    """The pack has already validated any slug present, so this only supplies the
    fallback for a case that named none."""
    return case.get("slug") or f"case-{case['id']}"


def manifest(case_dir: Path) -> dict | None:
    """The recorded arm assignment, or None if there is not a readable one."""
    try:
        parsed = json.loads(workspace.manifest_path(case_dir).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _settled(run_dir: Path) -> bool:
    """Whether this run needs nothing further: it ran, it is graded, and its pair
    was judged. The three predicates a resume checks per run, named once so
    ``complete`` and the per-run resume in ``_run_case`` cannot drift apart.
    """
    return (
        workspace.is_graded(run_dir)
        and not benchmark.failed(run_dir)
        and workspace.is_judged(run_dir)
    )


def complete(case_dir: Path) -> bool:
    """Whether this case is finished and worth keeping.

    A manifest on its own is not enough. It is written for a degraded case too, so
    keying the resume on its existence made a timed-out case permanent: every later
    call skipped it, and the iteration published a smaller sample for good.

    Nor is a run being graded enough on its own: ``grading.json`` is the mechanical
    grading, written whether or not the judging that pairs with it ever produced a
    verdict, so a case whose runs all succeeded but whose judging failed used to
    read as complete and sit there forever -- the documented recovery was deleting
    the case directory by hand. Requiring every run's own judging too is what lets
    a resume find that case again and only redo the judging that failed.
    """
    recorded = manifest(case_dir)
    if recorded is None:
        return False
    runs = [name for name in recorded if workspace.is_run_name(name)]
    if not runs:
        return False
    return all(_settled(case_dir / name) for name in runs)


def degraded_cases(iteration_dir: Path) -> list[str]:
    """The degraded cases in the whole iteration, read from the tree.

    Read rather than accumulated, because a resumed call only knows about the cases
    it ran itself and would otherwise publish ``cases_degraded: none`` over an
    iteration that has one.
    """
    found = []
    for case_dir in workspace.case_dirs(iteration_dir):
        recorded = manifest(case_dir)
        if recorded is None:
            continue
        runs = [name for name in recorded if workspace.is_run_name(name)]
        if any(benchmark.failed(case_dir / name) for name in runs):
            found.append(workspace.manifest_slug(recorded, case_dir))
    return sorted(found)


def judging_pairs(arms: dict[str, str], configs: list[str]) -> list[tuple[str, ...]]:
    """Which runs get judged against which.

    A judging call compares two attempts, so more than one run per arm means more
    than one call. Runs are paired by position within their own configuration --
    the first with-skill run against the first baseline run, and so on -- which is
    arbitrary and has to be: the runs of one arm are interchangeable, and any rule
    that preferred some pairings would be choosing which attempts get compared.
    """
    by_config = {config: [] for config in configs}
    for name in sorted(arms, key=workspace.run_index):
        by_config[arms[name]].append(name)
    return [tuple(pair) for pair in zip(*(by_config[config] for config in configs), strict=True)]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_state(iteration_dir: Path) -> dict:
    path = iteration_dir / STATE
    if not path.is_file():
        return {}
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def compute_input_hashes(
    skill: Path, snapshot: Path, pack: Path | None = None, settings: Path | None = None
) -> dict[str, str]:
    """The hashes that decide whether an iteration is being resumed on the terms
    it started on: the eval pack that scored it, the bundle that was staged for
    the with-skill arm, and -- when one exists -- the snapshot staged as the
    baseline. Content-only, so a checkout on a different machine or a fresh clone
    hashes the same as the one an iteration actually ran against.
    """
    hashes = {
        "pack": workspace.hash_file(evalpack.pack_path(skill, pack)),
        "bundle": workspace.hash_tree(skill),
    }
    if snapshot.is_dir():
        hashes["snapshot"] = workspace.hash_tree(snapshot)
    if settings is not None:
        hashes["runner_settings"] = workspace.hash_file(settings)
    return hashes


def _drifted_inputs(recorded: dict, current: dict) -> list[str]:
    names = set(recorded) | set(current)
    return sorted(name for name in names if recorded.get(name) != current.get(name))


def resolve_state(
    iteration_dir: Path,
    seed: str | None,
    runs: int,
    input_hashes: dict[str, str],
    *,
    allow_input_drift: bool = False,
    clock=_now,
) -> str:
    """The seed this iteration draws from, minted once and reused on resume.

    A resumed call that minted a fresh one published a seed that reproduced none of
    the arms already on disk, which is worse than publishing no seed at all.

    The run count is pinned alongside it, because the seed alone no longer determines
    the draw: ``assign_arms`` shuffles a list of ``configs * runs``, so the same seed
    at a different run count assigns the arms differently. Resuming at a different
    count re-ran the runs already on disk under an inverted assignment, failed on the
    manifest, and left the old one in place describing runs that no longer matched it
    -- and the next resume at the original count skipped the case as finished and
    scored it against that stale manifest.

    ``started_at`` is minted alongside the seed, on the same terms: written once, at
    the call that first creates the state, and left untouched by every resume after
    it. ``clock`` exists so a test can freeze it rather than asserting against the
    wall clock.

    ``input_hashes`` is minted the same way and then checked on every later call: a
    pack extended after this iteration started, a bundle edited mid-run, or a
    snapshot mutated after it was staged all make the runs already on disk describe
    something other than what a resumed call would score. Refusing is the default;
    ``allow_input_drift`` permits a deliberate resume anyway, and the drifted names
    are recorded in the state so the override itself is on the record.
    """
    path = iteration_dir / STATE
    state = read_state(iteration_dir)
    recorded = state.get("seed")
    recorded_runs = state.get("runs")
    if isinstance(recorded, str) and recorded:
        if seed is not None and seed != recorded:
            raise IterateError(
                f"{iteration_dir.name} already drew from seed {recorded!r}; running it "
                f"with {seed!r} would publish a seed that reproduces neither half"
            )
        if isinstance(recorded_runs, int) and recorded_runs != runs:
            raise IterateError(
                f"{iteration_dir.name} ran each arm {recorded_runs} time(s); finishing it "
                f"with --runs {runs} would assign the arms differently from the runs "
                "already on disk. Finish it as it started, or start a new iteration"
            )
        recorded_hashes = state.get("input_hashes")
        if isinstance(recorded_hashes, dict):
            drifted = _drifted_inputs(recorded_hashes, input_hashes)
            if drifted:
                if not allow_input_drift:
                    raise IterateError(
                        f"{iteration_dir.name} started against a different version of: "
                        f"{', '.join(drifted)}; resuming would score some runs under one "
                        "version and some under another. Pass --allow-input-drift to "
                        "resume anyway, or start a new iteration"
                    )
                already = set(state.get("input_drift_allowed") or [])
                if not already.issuperset(drifted):
                    state["input_drift_allowed"] = sorted(already | set(drifted))
                    path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        return recorded
    chosen = seed or secrets.token_hex(8)
    path.write_text(
        json.dumps(
            {
                "seed": chosen,
                "runs": runs,
                "started_at": clock(),
                "input_hashes": input_hashes,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return chosen


def _spend_estimate(
    skill: Path,
    *,
    iteration_number: int,
    cases: int,
    runs: int,
    arms: int,
    pack: Path | None = None,
) -> str:
    """A ballpark before anything is spawned, or an honest refusal rather than a
    made-up number. Sourced from the last iteration this skill committed, because
    nothing else on hand says what one run of this pack tends to cost -- failing
    closed applies to an estimate the same as to a recorded result.
    """
    summary = report.latest_summary(skill, before=iteration_number, pack=pack)
    if summary is None:
        return "spend estimate: no earlier iteration is committed for this skill; skipping it"
    mean_tokens = report.mean_runner_tokens(summary)
    if mean_tokens is None:
        return (
            f"spend estimate: {summary.get('iteration', 'the prior iteration')} recorded no "
            "runner token data; skipping it"
        )
    total = cases * arms * runs * mean_tokens
    return (
        f"spend estimate: {cases} case(s) x {arms} arm(s) x {runs} run(s) x "
        f"~{mean_tokens:,.0f} runner token(s)/run (from {summary.get('iteration')}) "
        f"~= ~{total:,.0f} runner tokens"
    )


def run_iteration(
    *,
    skill: Path,
    workspace_dir: Path,
    pack: dict,
    pack_dir: Path | None = None,
    adapter: Adapter,
    model: str,
    judge_adapter: Adapter | None = None,
    judge_model: str | None = None,
    iteration: int | None = None,
    baseline: str = "none",
    runs: int = 1,
    seed: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT,
    judge_timeout_seconds: float = DEFAULT_JUDGE_TIMEOUT,
    note: str | None = None,
    allow_input_drift: bool = False,
    clock=_now,
    progress: Progress = _silent,
    parallel: int = 1,
    preflight_probe: bool = False,
    resume_command: list[str] | None = None,
) -> Outcome:
    if baseline not in BASELINES:
        raise IterateError(f"unknown baseline {baseline!r}; choose one of {', '.join(BASELINES)}")
    if runs < 1:
        raise IterateError(f"--runs is how many times each arm runs each case, not {runs}")
    if parallel < 1:
        raise IterateError(
            f"--parallel is how many of a case's runs to execute at once, not {parallel}"
        )
    snapshot = workspace.snapshot_path(workspace_dir)
    if baseline == "snapshot" and not snapshot.is_dir():
        raise IterateError(
            "--baseline snapshot compares against the version that produced the last "
            "numbers, and no snapshot exists; run skill-eval snapshot first"
        )

    configs = [TREATMENT, BASELINE_CONFIG[baseline]]
    bundles = {TREATMENT: skill, "old_skill": snapshot, "without_skill": None}
    judge_model = judge_model or model
    # A runtime good enough to run a case is not automatically good enough to grade one,
    # and the judge is the instrument rather than the subject: holding it fixed is what
    # lets two runners be compared at all. Defaults to the runner's own when unnamed.
    judge_adapter = judge_adapter or adapter
    settings = evalpack.runner_settings(pack, evalpack.pack_dir(skill, pack_dir))
    if settings is not None and not getattr(adapter, "supports_settings", False):
        raise IterateError(
            f"the pack sets {evalpack.RUNNER_SETTINGS} and the {adapter.name} adapter "
            "cannot honour it; its runs would have different permissions from the ones "
            "the pack was written for"
        )

    if preflight_probe:
        health = adapter.check(model=model)
        if not health.ok:
            failing = "; ".join(f"{c.name}: {c.detail}" for c in health.checks if not c.ok)
            raise IterateError(f"--preflight-probe failed, refusing to start: {failing}")

    number = iteration if iteration is not None else workspace.next_iteration(
        workspace_dir, report.results_dir(skill, pack_dir)
    )
    progress(_spend_estimate(
        skill,
        iteration_number=number,
        cases=len(pack["evals"]),
        runs=runs,
        arms=len(configs),
        pack=pack_dir,
    ))
    iteration_dir = workspace.iteration_dir(workspace_dir, number)
    iteration_dir.mkdir(parents=True, exist_ok=True)
    workspace.record_note(iteration_dir, note)
    input_hashes = compute_input_hashes(skill, snapshot, pack_dir, settings)
    seed = resolve_state(
        iteration_dir, seed, runs, input_hashes, allow_input_drift=allow_input_drift, clock=clock
    )
    arms_rng, labels_rng = streams(seed)
    resume = (
        shlex.join([*resume_command, "--iteration", str(number)]) if resume_command else None
    )

    judge_failures, skipped = [], []
    cases_total = len(pack["evals"])
    streak = FailureStreak()
    try:
        for case_index, case in enumerate(pack["evals"], start=1):
            slug = case_slug(case)
            case_dir = workspace.case_dir(iteration_dir, case["id"])
            arms = workspace.assign_arms(configs, arms_rng, runs=runs)
            pairs = judging_pairs(arms, configs)
            orders = [judge.order_labels(list(pair), labels_rng) for pair in pairs]
            # Drawn before the resume check so a case keeps its position in both streams:
            # skipping the finished cases would otherwise hand their draws to the ones
            # still to run, and the recorded seed would not reproduce them.
            if complete(case_dir):
                skipped.append(slug)
                progress(f"case {case_index}/{cases_total} {slug}: already complete, skipping")
                continue

            judge_failures += _run_case(
                case,
                case_dir,
                slug,
                arms,
                pairs,
                orders,
                adapter=adapter,
                model=model,
                judge_adapter=judge_adapter,
                judge_model=judge_model,
                skill=skill,
                pack_dir=pack_dir,
                bundles=bundles,
                timeout_seconds=timeout_seconds,
                judge_timeout_seconds=judge_timeout_seconds,
                progress=progress,
                case_index=case_index,
                cases_total=cases_total,
                parallel=parallel,
                settings=settings,
                streak=streak,
            )
    except SkillEvalError as exc:
        # The state is on disk by now, so the same iteration can be finished rather
        # than paid for again.
        exc.resume = resume
        raise

    result = benchmark.aggregate(iteration_dir)
    degraded = degraded_cases(iteration_dir)
    if resume and (degraded or judge_failures):
        result["resume"] = resume
    final_state = read_state(iteration_dir)
    result["provenance"] = provenance.assemble(
        adapter,
        iteration_dir,
        judge_adapter=judge_adapter,
        model=model,
        judge_model=judge_model,
        seed=seed,
        cases_total=len(pack["evals"]),
        cases_included=len(result["cases"]),
        cases_degraded=degraded,
        judge_failures=judge_failures,
        runs_per_arm=runs,
        started_at=final_state.get("started_at") or "unknown",
        input_hashes=final_state.get("input_hashes") or input_hashes,
        input_drift_allowed=final_state.get("input_drift_allowed") or [],
        timeout_seconds=timeout_seconds,
        judge_timeout_seconds=judge_timeout_seconds,
        parallel=parallel,
        runner_settings=pack.get(evalpack.RUNNER_SETTINGS),
    )
    recorded_note = workspace.read_note(iteration_dir)
    if recorded_note:
        result["note"] = recorded_note
    benchmark.write(iteration_dir, result)
    results_path = report.write_results(skill, iteration_dir.name, result, pack_dir)
    summary_path = report.write_summary(skill, iteration_dir.name, result, pack_dir)

    return Outcome(
        iteration_dir=iteration_dir,
        results_path=results_path,
        benchmark=result,
        summary_path=summary_path,
        degraded=degraded,
        judge_failures=judge_failures,
        skipped=skipped,
    )


def _run_case(
    case: dict,
    case_dir: Path,
    slug: str,
    arms: dict[str, str],
    pairs: list[tuple[str, ...]],
    orders: list[dict[str, str]],
    *,
    adapter: Adapter,
    model: str,
    judge_adapter: Adapter,
    judge_model: str,
    skill: Path,
    bundles: dict[str, Path | None],
    pack_dir: Path | None = None,
    timeout_seconds: float,
    judge_timeout_seconds: float,
    progress: Progress = _silent,
    case_index: int = 1,
    cases_total: int = 1,
    parallel: int = 1,
    settings: Path | None = None,
    streak: FailureStreak | None = None,
) -> list[str]:
    """Run both arms of one case, grade and judge them, and write its manifest.

    ``arms``, ``pairs`` and ``orders`` are the caller's: the RNG draws that produced
    them stay in ``run_iteration``, which owns the two streams and has already
    decided this case is not being skipped. Returns the ``"{slug}: {reason}"``
    entries for whichever pairs the judge failed to grade.

    ``progress`` is told the case's slug and each run's own name -- never which
    configuration a run held, the one fact this module exists to keep unreadable
    until every verdict is in.

    ``parallel`` bounds how many of this case's pending runs execute at once, over
    a thread pool rather than a rewrite: ``runner.execute`` already blocks on a
    ``subprocess.run`` call, so a pool of threads over the existing blocking calls
    is the whole of what parallelism needs here. Every run's arm was already drawn
    in ``run_iteration`` before any of this starts, so running them out of order
    touches no seed stream and reveals nothing -- a run still only ever sees its own
    working directory. Judging stays a plain sequential loop below, unconditionally:
    a judging call is one round trip about work already done, and parallelising it
    would buy nothing this codebase measures.
    """
    where = f"case {case_index}/{cases_total} {slug}"
    names = sorted(arms, key=workspace.run_index)
    run_dirs = {}
    pending = []
    for run_name in names:
        run_dir = case_dir / run_name
        if workspace.is_graded(run_dir) and not benchmark.failed(run_dir):
            run_dirs[run_name] = run_dir
            progress(f"{where}: {run_name} reused from an earlier pass")
        else:
            pending.append(run_name)

    def spawn(run_name: str) -> tuple[str, Path]:
        bundle = bundles[arms[run_name]]
        record = runner.execute(
            adapter,
            case,
            case_dir / run_name,
            model=model,
            files_root=pack_dir if pack_dir is not None else skill,
            skill_bundle=bundle,
            skill_name=skill.name if bundle is not None else None,
            timeout_seconds=timeout_seconds,
            external_pack=pack_dir is not None,
            settings=settings,
        )
        grade.write_grading(record.run_dir, grade.grade_case(case, record.run_dir))
        progress(f"{where}: {run_name} {'ok' if record.ok else 'failed'}")
        return run_name, record.run_dir

    if pending:
        if parallel > 1:
            with ThreadPoolExecutor(max_workers=parallel) as pool:
                # ``pool.map`` submits every pending run up front and only raises when
                # its generator is walked past the failed one, by which point every
                # later run is already dispatched and spending -- an AdapterError three
                # runs in still let the rest execute. Submitting by hand and cancelling
                # on the way out is what actually stops the runs that have not started.
                futures = {pool.submit(spawn, name): name for name in pending}
                try:
                    for future in as_completed(futures):
                        run_name, run_dir = future.result()
                        run_dirs[run_name] = run_dir
                except BaseException:
                    for f in futures:
                        f.cancel()
                    raise
        else:
            for run_name in pending:
                run_name, run_dir = spawn(run_name)
                run_dirs[run_name] = run_dir

    judge_failures = []
    for sequence, (pair, order) in enumerate(zip(pairs, orders, strict=True), start=1):
        if any(not workspace.is_graded(run_dirs[name]) for name in pair):
            continue
        if any(benchmark.failed(run_dirs[name]) for name in pair):
            continue
        if all(workspace.is_judged(run_dirs[name]) for name in pair):
            progress(f"{where}: pair {sequence}/{len(pairs)} already judged")
            continue
        judgement = judge.judge_case(
            judge_adapter,
            case,
            {name: run_dirs[name] for name in pair},
            model=judge_model,
            order=order,
            sequence=sequence,
            timeout_seconds=judge_timeout_seconds,
        )
        progress(
            f"{where}: judged pair {sequence}/{len(pairs)} {'ok' if judgement.ok else 'failed'}"
        )
        if streak is not None:
            streak.record(judgement.failure)
        if judgement.ok:
            judge.write(judgement, case, run_dirs)
        else:
            judge_failures.append(f"{slug}: {judgement.failure}")

    workspace.write_manifest(case_dir, slug, arms)
    for run_dir in run_dirs.values():
        _record_from_session(adapter, run_dir, skill.name)
    return judge_failures


def _record_from_session(adapter: Adapter, run_dir: Path, skill_name: str) -> None:
    """Write what the run's session shows into its timing record: ``skill_activated``
    (True, False, or None for unknown) and ``tool_calls`` (None for unknown). Both
    differ by arm, which is why they wait for the manifest.

    Every run is checked against the same skill name, whichever arm it was, so a
    baseline run reads False by detection rather than by being told its arm.
    """
    timing_path = run_dir / workspace.TIMING
    timing = benchmark.load_json(timing_path)
    if not isinstance(timing, dict):
        return
    detect = getattr(adapter, "activated", None)
    read_tools = getattr(adapter, "tool_calls", None)
    session_id = timing.get("session_id")
    timing["skill_activated"] = detect(session_id, skill_name) if detect and session_id else None
    timing["tool_calls"] = read_tools(session_id) if read_tools and session_id else None
    timing_path.write_text(json.dumps(timing, indent=2) + "\n", encoding="utf-8")
