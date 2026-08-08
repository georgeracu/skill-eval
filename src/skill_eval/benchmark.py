"""Aggregate one eval iteration into benchmark.json.

Walks iteration-N/eval-*/ case directories, merges mechanical (grading.json)
and judge (judge_grading.json) results with timing.json, computes per-configuration
statistics and the with-skill delta.

A case is read through its manifest.json, which maps configuration-blind run
directories to their arm. The manifest is written last, so a case without one
did not finish: it is named under "cases_incomplete" and left out of the
statistics rather than counted as a run that scored nothing.
"""

import json
import statistics
from pathlib import Path

from . import workspace

CONFIGS = ("with_skill", "without_skill", "old_skill")
METRICS = ("pass_rate", "time_seconds", "tokens")


def load_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def case_runs(case_dir: Path, manifest: dict) -> dict[str, Path]:
    return {
        config: case_dir / run_name
        for run_name, config in manifest.items()
        if config in CONFIGS
    }


def collect_run(run_dir: Path) -> dict | None:
    mechanical = load_json(run_dir / "grading.json")
    judge = load_json(run_dir / "judge_grading.json")
    if mechanical is None and judge is None:
        return None
    results = []
    for grading in (mechanical, judge):
        if grading:
            results.extend(grading.get("assertion_results", []))
    passed = sum(1 for r in results if r.get("passed"))
    timing = load_json(run_dir / "timing.json") or {}
    return {
        "passed": passed,
        "failed": len(results) - passed,
        "total": len(results),
        "pass_rate": round(passed / len(results), 4) if results else None,
        "duration_ms": timing.get("duration_ms"),
        "total_tokens": timing.get("total_tokens"),
    }


def stat_block(values: list[float]) -> dict | None:
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {
        "mean": round(statistics.mean(values), 4),
        "stddev": round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0,
    }


def aggregate(iteration_dir: Path) -> dict:
    cases: dict[str, dict] = {}
    incomplete: list[str] = []

    for case_dir in workspace.case_dirs(iteration_dir):
        manifest = load_json(workspace.manifest_path(case_dir))
        if manifest is None:
            incomplete.append(case_dir.name)
            continue
        runs = {}
        for config, run_dir in case_runs(case_dir, manifest).items():
            run = collect_run(run_dir)
            if run:
                runs[config] = run
        if runs:
            cases[manifest.get("slug", case_dir.name)] = runs
        else:
            incomplete.append(case_dir.name)

    configs_present = [c for c in CONFIGS if any(c in runs for runs in cases.values())]
    run_summary = {}
    for config in configs_present:
        runs = [case[config] for case in cases.values() if config in case]
        run_summary[config] = {
            "pass_rate": stat_block([r["pass_rate"] for r in runs]),
            "time_seconds": stat_block(
                [r["duration_ms"] / 1000 for r in runs if r["duration_ms"] is not None]
            ),
            "tokens": stat_block([r["total_tokens"] for r in runs]),
        }

    baseline = next((c for c in ("without_skill", "old_skill") if c in run_summary), None)
    if "with_skill" in run_summary and baseline:
        delta = {}
        for metric in METRICS:
            with_stat = run_summary["with_skill"].get(metric)
            base_stat = run_summary[baseline].get(metric)
            if with_stat and base_stat:
                delta[metric] = round(with_stat["mean"] - base_stat["mean"], 4)
        run_summary["delta"] = delta

    return {
        "run_summary": run_summary,
        "cases": cases,
        "baseline": baseline,
        "cases_incomplete": incomplete,
    }


def write(iteration_dir: Path, benchmark: dict) -> Path:
    path = iteration_dir / "benchmark.json"
    path.write_text(json.dumps(benchmark, indent=2) + "\n", encoding="utf-8")
    return path
