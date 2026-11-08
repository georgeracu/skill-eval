"""Say what a number is worth, beside the number.

A pass rate without the runtime, the models and the coverage that produced it is
unreadable six months later and uncomparable between two people, because everyone
runs a different model behind the same command. The block records what was measured
rather than asserting that the measurement was clean: ``sandbox`` names the mechanism
instead of claiming isolation, and ``network_isolated`` is stated because it is
always false.

Models are read back from the runs rather than taken from the flag, because the
flag says ``sonnet`` and the run resolves it. Two runs on different context windows
otherwise carry identical provenance and different scores with nothing between them.
"""

import json
from pathlib import Path

from . import __version__, workspace
from .adapters import Adapter
from .adapters._shared import as_int


def observed_models(iteration_dir: Path) -> tuple[list[str], list[str]]:
    """The models the runs actually billed, distinct and sorted."""
    resolved: set[str] = set()
    canonical: set[str] = set()
    for run_dir in _run_dirs(iteration_dir):
        timing = _load(run_dir / workspace.TIMING)
        for key, into in (("model", resolved), ("model_canonical", canonical)):
            value = timing.get(key)
            if isinstance(value, str) and value:
                into.add(value)
    return sorted(resolved), sorted(canonical)


def observed_judge_models(iteration_dir: Path) -> list[str]:
    """The model that actually judged, read back the same way as the runners.

    ``--judge-model sonnet`` and ``claude-sonnet-5`` are not the same statement, and
    a block that resolves one of them and not the other invites the reader to assume
    both were resolved.
    """
    found: set[str] = set()
    for run_dir in _run_dirs(iteration_dir):
        judged_by = _load(run_dir / workspace.JUDGE_GRADING).get("judged_by")
        model = judged_by.get("model") if isinstance(judged_by, dict) else None
        if isinstance(model, str) and model:
            found.add(model)
    return sorted(found)


def observed_judge_tokens(iteration_dir: Path) -> int:
    """Every token spent judging this iteration, tokens in cost out.

    Summed over every call in every ``judge-N.json``, including a call that was
    asked again after an unreadable reply: the retry spent tokens too, and it is
    already in the same file's ``calls`` list, so no extra recording is needed to
    reach it. Dollar figures stay in the workspace, since they tie a committed
    record to one vendor's pricing on one day; tokens are what the committed
    record can carry.
    """
    total = 0
    for case in workspace.case_dirs(iteration_dir):
        for path in case.glob("judge-*.json"):
            record = _load(path)
            calls = record.get("calls")
            if not isinstance(calls, list):
                continue
            for call in calls:
                if isinstance(call, dict):
                    total += as_int(call.get("total_tokens"))
    return total


def observed_label_pass_rates(iteration_dir: Path) -> dict[str, dict]:
    """Pass rate tallied by the judge's own A/B label, across every run judged.

    Label order is drawn independently of the arm assignment, so a drift here is
    a property of the judge rather than of either arm -- a residual position
    preference that nine pairs is too few to average away on its own. Computed
    once every verdict in the iteration is written, from ``judged_by.label`` in
    each run's own ``judge_grading.json``, so it aggregates after blindness has
    already done its job rather than weakening it.
    """
    tally: dict[str, list[int]] = {}
    for run_dir in _run_dirs(iteration_dir):
        grading = _load(run_dir / workspace.JUDGE_GRADING)
        judged_by = grading.get("judged_by")
        label = judged_by.get("label") if isinstance(judged_by, dict) else None
        results = grading.get("assertion_results")
        if not isinstance(label, str) or not label or not isinstance(results, list):
            continue
        passed = sum(1 for r in results if isinstance(r, dict) and r.get("passed"))
        total = len(results)
        if total == 0:
            continue
        counts = tally.setdefault(label, [0, 0])
        counts[0] += passed
        counts[1] += total
    return {
        label: {"passed": passed, "total": total, "pass_rate": round(passed / total, 4)}
        for label, (passed, total) in sorted(tally.items())
    }


def _run_dirs(iteration_dir: Path):
    for case in workspace.case_dirs(iteration_dir):
        yield from workspace.existing_run_dirs(case)


def assemble(
    adapter: Adapter,
    iteration_dir: Path,
    *,
    judge_adapter: Adapter | None = None,
    model: str,
    judge_model: str,
    seed: str,
    cases_total: int,
    cases_included: int,
    cases_degraded: list[str],
    judge_failures: list[str],
    runs_per_arm: int = 1,
    started_at: str = "unknown",
    input_hashes: dict[str, str] | None = None,
    input_drift_allowed: list[str] | None = None,
    timeout_seconds: float | None = None,
    judge_timeout_seconds: float | None = None,
    parallel: int = 1,
    runner_settings: str | None = None,
) -> dict:
    models, canonical = observed_models(iteration_dir)
    hashes = input_hashes or {}
    result = {
        "harness_version": __version__,
        "adapter": adapter.name,
        "runtime_version": _version(adapter),
        "runner_model": models,
        "runner_model_canonical": canonical,
        "runner_model_requested": model,
        "judge_adapter": (judge_adapter or adapter).name,
        "judge_model": observed_judge_models(iteration_dir),
        "judge_model_requested": judge_model,
        "judge_tokens": observed_judge_tokens(iteration_dir),
        "timeout_seconds": timeout_seconds,
        "judge_timeout_seconds": judge_timeout_seconds,
        "label_pass_rates": observed_label_pass_rates(iteration_dir),
        "sandbox": adapter.sandbox + (" + runner settings" if runner_settings else ""),
        "network_isolated": False,
        "seed": seed,
        "runs_per_arm": runs_per_arm,
        "parallel": parallel,
        "started_at": started_at,
        "pack_hash": hashes.get("pack"),
        "bundle_hash": hashes.get("bundle"),
        "cases_total": cases_total,
        "cases_included": cases_included,
        "cases_degraded": sorted(cases_degraded),
        "judge_failures": sorted(judge_failures),
        "input_drift_allowed": sorted(input_drift_allowed) if input_drift_allowed else [],
    }
    if "snapshot" in hashes:
        result["snapshot_hash"] = hashes["snapshot"]
    if runner_settings:
        result["runner_settings"] = runner_settings
        result["runner_settings_hash"] = hashes.get("runner_settings")
    return result


def _version(adapter: Adapter) -> str:
    try:
        return adapter.version() or "unknown"
    except Exception:
        return "unknown"


def _load(path: Path) -> dict:
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}
