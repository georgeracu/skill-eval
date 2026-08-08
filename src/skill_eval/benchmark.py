"""Aggregate one eval iteration into benchmark.json.

Walks iteration-N/eval-*/ case directories, merges mechanical (grading.json) and
judge (judge_grading.json) results with timing.json, and computes per-configuration
statistics and the with-skill delta.

Two rules keep a published number honest. Nothing is silently dropped: every
``eval-*`` entry on disk appears either in ``cases`` or in ``cases_incomplete``.
And nothing is silently counted: a delta is only reported between two statistics
drawn from the same number of runs, so a metric one arm happens to be missing
cannot read as an improvement.
"""

import json
import statistics
from collections import Counter
from pathlib import Path

from . import workspace

CONFIGS = ("with_skill", "without_skill", "old_skill")
METRICS = ("pass_rate", "time_seconds", "tokens")

UNREADABLE = object()
"""A file that exists but is not the artefact it should be. Distinct from absent,
because dropping its assertions would rescore the run instead of marking the case
unfinished."""


def load_json(path: Path) -> dict | None | object:
    if not path.is_file():
        return None
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return UNREADABLE
    return UNREADABLE if parsed is None else parsed


def _assertions(grading: object) -> list | None:
    if grading is None:
        return []
    if not isinstance(grading, dict):
        return None
    results = grading.get("assertion_results", [])
    return results if isinstance(results, list) else None


def case_runs(case_dir: Path, manifest: dict) -> dict[str, Path]:
    return {
        config: case_dir / run_name
        for run_name, config in manifest.items()
        if config in CONFIGS and workspace.is_run_name(run_name)
    }


def failed(run_dir: Path) -> bool:
    """Whether the runner wrote this run down as one that did not complete.

    The runner records timeouts, non-zero exits, denied tools and runs that stopped
    short of their own answer in ``timing.json``. Scoring one anyway does not merely
    add noise: a timed-out arm contributes a pass rate near zero, a duration equal to
    the timeout and no tokens at all, so the skill is published as worse, slower and
    cheaper on the strength of a run that never happened. A timing file that cannot
    be read is treated the same way, since the one field that would clear the run is
    exactly the field that is missing.
    """
    timing = load_json(run_dir / workspace.TIMING)
    if timing is UNREADABLE:
        return True
    return bool(isinstance(timing, dict) and timing.get("failure"))


def collect_run(run_dir: Path) -> dict | None:
    if failed(run_dir):
        return None
    results = []
    for name in (workspace.GRADING, workspace.JUDGE_GRADING):
        found = _assertions(load_json(run_dir / name))
        if found is None:
            return None
        results.extend(found)
    if not results:
        return None
    passed = sum(1 for r in results if isinstance(r, dict) and r.get("passed"))
    timing = load_json(run_dir / workspace.TIMING)
    if not isinstance(timing, dict):
        timing = {}
    return {
        "passed": passed,
        "failed": len(results) - passed,
        "total": len(results),
        "pass_rate": round(passed / len(results), 4),
        "duration_ms": _number(timing.get("duration_ms")),
        "total_tokens": _number(timing.get("total_tokens")),
    }


def _number(value: object) -> float | int | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def stat_block(values: list[float]) -> dict | None:
    values = [v for v in values if v is not None]
    if not values:
        return None
    return {
        "mean": round(statistics.mean(values), 4),
        "stddev": round(statistics.pstdev(values), 4) if len(values) > 1 else 0.0,
        "n": len(values),
    }


def aggregate(iteration_dir: Path) -> dict:
    scored: list[tuple[Path, str, dict, frozenset]] = []
    incomplete: list[str] = []

    numbered = workspace.case_dirs(iteration_dir)
    for case_dir in numbered:
        manifest = load_json(workspace.manifest_path(case_dir))
        if not isinstance(manifest, dict):
            incomplete.append(case_dir.name)
            continue
        declared = case_runs(case_dir, manifest)
        on_disk = {path.name for path in workspace.existing_run_dirs(case_dir)}
        runs = {config: collect_run(path) for config, path in declared.items()}
        undeclared = on_disk - {path.name for path in declared.values()}
        if not declared or undeclared or any(run is None for run in runs.values()):
            incomplete.append(case_dir.name)
            continue
        slug = manifest.get("slug")
        scored.append((
            case_dir,
            slug if isinstance(slug, str) and slug.strip() else case_dir.name,
            runs,
            frozenset(declared),
        ))

    scored, mismatched = _same_arms(scored)
    incomplete += mismatched
    incomplete += sorted(
        path.name
        for path in iteration_dir.glob(f"{workspace.CASE_PREFIX}*")
        if path.name not in {p.name for p in numbered}
    )

    cases: dict[str, dict] = {}
    for case_dir, slug, runs, _ in scored:
        cases[_unique(cases, slug, case_dir)] = runs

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
        run_summary["delta"] = _delta(run_summary["with_skill"], run_summary[baseline])

    return {
        "run_summary": run_summary,
        "cases": cases,
        "baseline": baseline,
        "cases_incomplete": incomplete,
    }


def _same_arms(scored: list[tuple]) -> tuple[list[tuple], list[str]]:
    """Keep only the cases that compare the same arms.

    Averaging with_skill over more cases than the baseline and calling the
    difference the skill's effect is the failure this whole module exists to
    avoid, and a per-case completeness check does not catch it.
    """
    if not scored:
        return scored, []
    counts = Counter(arms for _, _, _, arms in scored)
    agreed = max(counts, key=lambda arms: (counts[arms], len(arms), sorted(arms)))
    keep = [entry for entry in scored if entry[3] == agreed]
    dropped = sorted(entry[0].name for entry in scored if entry[3] != agreed)
    return keep, dropped


def _delta(with_skill: dict, baseline: dict) -> dict:
    delta = {}
    for metric in METRICS:
        left, right = with_skill.get(metric), baseline.get(metric)
        if left and right and left["n"] == right["n"]:
            delta[metric] = round(left["mean"] - right["mean"], 4)
    return delta


def _unique(cases: dict, slug: str, case_dir: Path) -> str:
    """Two cases may carry the same operator-written slug; neither may overwrite the other."""
    if slug not in cases:
        return slug
    candidate = f"{slug} ({case_dir.name})"
    suffix = 2
    while candidate in cases:
        candidate = f"{slug} ({case_dir.name} #{suffix})"
        suffix += 1
    return candidate


def write(iteration_dir: Path, benchmark: dict) -> Path:
    path = iteration_dir / "benchmark.json"
    path.write_text(json.dumps(benchmark, indent=2) + "\n", encoding="utf-8")
    return path
