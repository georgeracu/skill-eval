"""Run every case in a pack, both arms, and publish the numbers.

One call rather than four, because intermediate state is the only thing the
operator could observe and there is nothing to observe if it never exists. Within
a case the order is fixed: build and spawn both runs, grade them mechanically,
judge them blind, and only then write the manifest that says which run was which.

Two generators, drawn from one seed and never from each other. One assigns the
arms, the other orders the judge's labels. A single stream would make the label a
function of the arm, and a judge that favours the first attempt it reads would then
favour the same arm every time.
"""

import secrets
from dataclasses import dataclass, field
from pathlib import Path
from random import Random

from . import SkillEvalError, benchmark, grade, judge, provenance, report, runner, workspace
from .adapters import DEFAULT_TIMEOUT, Adapter

BASELINES = ("none", "snapshot")
BASELINE_CONFIG = {"none": "without_skill", "snapshot": "old_skill"}
TREATMENT = "with_skill"


class IterateError(SkillEvalError):
    """The iteration cannot start on the terms it was asked for."""


@dataclass(frozen=True)
class Outcome:
    iteration_dir: Path
    results_path: Path
    benchmark: dict
    degraded: list[str] = field(default_factory=list)
    judge_failures: list[str] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)


def streams(seed: str) -> tuple[Random, Random]:
    """The arm generator and the label generator, independent by construction."""
    return Random(f"{seed}:arms"), Random(f"{seed}:labels")


def case_slug(case: dict) -> str:
    slug = case.get("slug")
    return slug.strip() if isinstance(slug, str) and slug.strip() else f"case-{case['id']}"


def run_iteration(
    *,
    skill: Path,
    workspace_dir: Path,
    pack: dict,
    adapter: Adapter,
    model: str,
    judge_model: str | None = None,
    iteration: int | None = None,
    baseline: str = "none",
    seed: str | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT,
) -> Outcome:
    if baseline not in BASELINES:
        raise IterateError(f"unknown baseline {baseline!r}; choose one of {', '.join(BASELINES)}")
    snapshot = workspace.snapshot_path(workspace_dir)
    if baseline == "snapshot" and not snapshot.is_dir():
        raise IterateError(
            "--baseline snapshot compares against the version that produced the last "
            "numbers, and no snapshot exists; run skill-eval snapshot first"
        )

    configs = [TREATMENT, BASELINE_CONFIG[baseline]]
    bundles = {TREATMENT: skill, "old_skill": snapshot, "without_skill": None}
    judge_model = judge_model or model
    seed = seed or secrets.token_hex(8)
    arms_rng, labels_rng = streams(seed)

    number = iteration if iteration is not None else workspace.next_iteration(workspace_dir)
    iteration_dir = workspace.iteration_dir(workspace_dir, number)
    iteration_dir.mkdir(parents=True, exist_ok=True)

    degraded, judge_failures, skipped = [], [], []
    for case in pack["evals"]:
        slug = case_slug(case)
        case_dir = workspace.case_dir(iteration_dir, case["id"])
        arms = workspace.assign_arms(configs, arms_rng)
        order = judge.order_labels(list(arms), labels_rng)
        # Drawn before the resume check so a case keeps its position in both streams:
        # skipping the finished cases would otherwise hand their draws to the ones
        # still to run, and the seed in the provenance block would not reproduce them.
        if workspace.manifest_path(case_dir).is_file():
            skipped.append(slug)
            continue

        run_dirs = {}
        failed = False
        for run_name, config in sorted(arms.items()):
            bundle = bundles[config]
            record = runner.execute(
                adapter,
                case,
                case_dir / run_name,
                model=model,
                files_root=skill,
                skill_bundle=bundle,
                skill_name=skill.name if bundle is not None else None,
                timeout_seconds=timeout_seconds,
            )
            grade.write_grading(record.run_dir, grade.grade_case(case, record.run_dir))
            run_dirs[run_name] = record.run_dir
            failed = failed or not record.ok

        if failed:
            degraded.append(slug)
        else:
            judgement = judge.judge_case(
                adapter,
                case,
                run_dirs,
                model=judge_model,
                order=order,
                timeout_seconds=timeout_seconds,
            )
            if judgement.ok:
                judge.write(judgement, case, run_dirs)
            else:
                judge_failures.append(f"{slug}: {judgement.failure}")

        workspace.write_manifest(case_dir, slug, arms)

    result = benchmark.aggregate(iteration_dir)
    result["provenance"] = provenance.assemble(
        adapter,
        iteration_dir,
        model=model,
        judge_model=judge_model,
        seed=seed,
        cases_total=len(pack["evals"]),
        cases_included=len(result["cases"]),
        cases_degraded=degraded,
        judge_failures=judge_failures,
    )
    benchmark.write(iteration_dir, result)
    results_path = report.write_results(skill, iteration_dir.name, result)

    return Outcome(
        iteration_dir=iteration_dir,
        results_path=results_path,
        benchmark=result,
        degraded=degraded,
        judge_failures=judge_failures,
        skipped=skipped,
    )
