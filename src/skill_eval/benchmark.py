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


def case_runs(case_dir: Path, manifest: dict) -> dict[str, list[Path]]:
    """Every run of each configuration, in run order.

    A configuration holds more than one run when the iteration was asked for more
    than one, and the whole point of asking is that they are averaged rather than
    one of them being picked.
    """
    found: dict[str, list[Path]] = {}
    names = sorted(
        (name for name in manifest if workspace.is_run_name(name)), key=workspace.run_index
    )
    for name in names:
        config = manifest[name]
        if config in CONFIGS:
            found.setdefault(config, []).append(case_dir / name)
    return found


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


def unjudged(run_dir: Path) -> bool:
    """Whether this run completed and its judging did not.

    Every case is judged, so a completed run with no verdict on disk is one whose
    judging call failed. Scoring it on its mechanical assertions alone once published
    a delta of -0.25 from an iteration in which every judging call had failed and no
    criterion had been graded at all (#41).
    """
    return not failed(run_dir) and not (run_dir / workspace.JUDGE_GRADING).is_file()


def activated(run_dir: Path) -> bool | None:
    """Whether this run loaded the skill: True, False, or None for unknown."""
    timing = load_json(run_dir / workspace.TIMING)
    value = timing.get("skill_activated") if isinstance(timing, dict) else None
    return value if isinstance(value, bool) else None


def inconclusive(activation: dict[str, list[bool | None]]) -> bool:
    """Whether no with-skill run of the case loaded the skill.

    The case then measured the baseline against itself, and its delta says nothing
    about the skill. Unknown never counts as not loaded, so a runtime with no session
    record cannot exclude a case.
    """
    runs = activation.get("with_skill")
    return bool(runs) and all(value is False for value in runs)


def collect_run(run_dir: Path) -> dict | None:
    if failed(run_dir) or unjudged(run_dir):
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
        "checks": [
            {"text": r.get("text"), "passed": bool(r.get("passed"))}
            for r in results
            if isinstance(r, dict)
        ],
    }


def _number(value: object) -> float | int | None:
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _pair_up(declared: dict[str, list[Path]]) -> tuple[dict[str, dict] | None, int]:
    """One case's runs, pooled per configuration, over the positions every arm can score.

    Runs are paired by position across the arms -- the first with-skill run against the
    first baseline run -- and a judging call grades one pair, so an unreadable reply
    costs the pair rather than the case. Losing the whole case was the original
    behaviour and it was wrong twice over: a single self-corrected judge reply threw
    away two soundly judged pairs, and it contradicted what the operator prose already
    promised, that a case can sit in ``judge_failures`` with some of its pairs judged
    and some not.

    A position is kept only when every arm can score it, which is what keeps the
    comparison symmetric. Dropping the pair from one arm alone would score that arm
    over fewer runs than the other, and refusing that is the whole job here.

    Also returns how many positions were dropped because their runs completed and
    their judging failed, so the report can say what the delta leaves out.
    """
    lengths = {len(paths) for paths in declared.values()}
    if len(lengths) != 1:
        return None, 0
    positions = lengths.pop()
    collected = {
        config: [collect_run(path) for path in paths] for config, paths in declared.items()
    }
    kept = [
        index
        for index in range(positions)
        if all(runs[index] is not None for runs in collected.values())
    ]
    dropped = sum(
        1
        for index in range(positions)
        if not any(failed(paths[index]) for paths in declared.values())
        and any(unjudged(paths[index]) for paths in declared.values())
    )
    if not kept:
        return None, dropped
    return {
        config: _pool([runs[index] for index in kept]) for config, runs in collected.items()
    }, dropped


def _pool(collected: list[dict]) -> dict:
    """One configuration's kept runs of one case, as a single block.

    Assertions are pooled rather than averaged over per-run rates, so each judgement
    weighs the same and the number says plainly how many it rests on. Runs of one case
    do not always carry the same number of checks, and a mean over rates would give a
    run with few of them the weight of one with many.

    Each run's own score is kept beside the pooled one because a mean hides the shape
    that matters. Measured on an A/A run, one baseline run of ``first-pack`` scored 0 of
    6 by stopping to ask permission to run a command instead of doing the work, while
    its siblings scored 3 and 5: an arm reported as 0.4444 was two ordinary runs and one
    that never started. A reader who cannot see 0/6, 3/6 and 5/6 cannot tell that case
    from three runs that each half-succeeded, and the two want opposite fixes. The
    denominator travels with the score for the same reason it is pooled.

    Each graded thing is also pooled under its own text -- mechanical assertions and
    criteria alike -- so the committed record can say whether one clause held, not just
    how many did. Checks sharing a text pool per occurrence, because two can earn the
    same one -- a needle searched in the transcript and again in the outputs -- and
    merging them would say a clause both held and did not, on a total above the run
    count.

    The occurrence index travels with each emitted row, so a reader matching checks
    across arms reads it rather than re-deriving it from the row order.
    """
    checks: dict[tuple[str, int], dict] = {}
    for run in collected:
        seen: Counter = Counter()
        for check in run["checks"]:
            entry = checks.setdefault(
                (check["text"], seen[check["text"]]), {"passed": 0, "total": 0}
            )
            seen[check["text"]] += 1
            entry["total"] += 1
            entry["passed"] += 1 if check["passed"] else 0
    passed = sum(run["passed"] for run in collected)
    total = sum(run["total"] for run in collected)
    durations = [run["duration_ms"] for run in collected if run["duration_ms"] is not None]
    tokens = [run["total_tokens"] for run in collected if run["total_tokens"] is not None]
    return {
        "passed": passed,
        "failed": total - passed,
        "total": total,
        "pass_rate": round(passed / total, 4),
        "duration_ms": round(statistics.mean(durations), 4) if durations else None,
        "total_tokens": round(statistics.mean(tokens), 4) if tokens else None,
        "runs": len(collected),
        "per_run": [
            {"passed": run["passed"], "total": run["total"], "pass_rate": run["pass_rate"]}
            for run in collected
        ],
        "checks": [
            {"text": text, "occurrence": occurrence, **counts}
            for (text, occurrence), counts in checks.items()
        ],
    }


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
    inconclusive_cases: list[str] = []
    activation: dict[str, dict[str, list[bool | None]]] = {}
    pairs_unjudged = 0

    numbered = workspace.case_dirs(iteration_dir)
    for case_dir in numbered:
        manifest = load_json(workspace.manifest_path(case_dir))
        if not isinstance(manifest, dict):
            incomplete.append(case_dir.name)
            continue
        declared = case_runs(case_dir, manifest)
        on_disk = {path.name for path in workspace.existing_run_dirs(case_dir)}
        if declared:
            activation[case_dir.name] = {
                config: [activated(path) for path in paths] for config, paths in declared.items()
            }
            if inconclusive(activation[case_dir.name]):
                inconclusive_cases.append(case_dir.name)
                incomplete.append(case_dir.name)
                continue
        runs, dropped = _pair_up(declared) if declared else (None, 0)
        pairs_unjudged += dropped
        undeclared = on_disk - {path.name for paths in declared.values() for path in paths}
        if not declared or undeclared or runs is None:
            incomplete.append(case_dir.name)
            continue
        scored.append((
            case_dir,
            workspace.manifest_slug(manifest, case_dir),
            runs,
            frozenset(runs),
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
        "cases_inconclusive": inconclusive_cases,
        "pairs_unjudged": pairs_unjudged,
        "activation": activation,
    }


def _same_arms(scored: list[tuple]) -> tuple[list[tuple], list[str]]:
    """Keep only the cases that compare the same arms.

    Averaging with_skill over more cases than the baseline and calling the
    difference the skill's effect is the failure this whole module exists to
    avoid, and a per-case completeness check does not catch it.

    Which arms, not how many runs of them. A case that lost a pair to a failed
    judging is scored over fewer runs than its neighbours and still compares the same
    two arms to each other, so its rate belongs in the mean; the count it rests on is
    in the case block as ``runs``. Keeping the run count in this signature is what
    made one bad judging discard the case after ``_pair_up`` had already saved it.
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
