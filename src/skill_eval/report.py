"""Render an iteration's benchmark as the results file the target skill commits.

Provenance goes above the numbers: a pass rate without the runtime, models, and
coverage that produced it is unreadable six months later and uncomparable
between two people.
"""

import json
import re
import statistics
from pathlib import Path

from . import SkillEvalError
from .benchmark import CONFIGS, METRICS

RESULTS_DIR = Path("evals") / "results"

DEFAULT_FORMAT = "+.4f"
DELTA_FORMAT = {"pass_rate": "+.4f", "time_seconds": "+.2f", "tokens": "+,.0f"}

PROVENANCE_ORDER = (
    "harness_version",
    "adapter",
    "runtime_version",
    "runner_model",
    "runner_model_canonical",
    "runner_model_requested",
    "judge_model",
    "judge_model_requested",
    "judge_tokens",
    "timeout_seconds",
    "judge_timeout_seconds",
    "sandbox",
    "runner_settings",
    "runner_settings_hash",
    "network_isolated",
    "seed",
    "runs_per_arm",
    "parallel",
    "pack_hash",
    "bundle_hash",
    "snapshot_hash",
    "input_drift_allowed",
    "cases_total",
    "cases_included",
    "cases_degraded",
    "judge_failures",
    "label_pass_rates",
)

RESULTS_EXCLUDED = frozenset({"started_at"})
"""Fields recorded in provenance but kept out of the committed results file.
``started_at`` is workspace record-keeping, not part of what a reader compares
between iterations, and rendering it would break the byte-stability a re-render
of the same benchmark is expected to hold."""


def render(benchmark: dict, iteration_name: str) -> str:
    lines = [f"# Eval results — {iteration_name}", ""]
    lines += _hypothesis(benchmark.get("note"))
    lines += _provenance(benchmark.get("provenance"))
    lines += _resume(benchmark.get("resume"))
    lines += _summary(benchmark)
    lines += _regressions(benchmark)
    lines += _per_case(benchmark)
    lines += _activation(benchmark.get("activation"))
    lines += _per_check(benchmark)
    lines += _incomplete(benchmark)
    return "\n".join(lines)


def _hypothesis(note: object) -> list[str]:
    """What this iteration is testing, when the operator said so at iterate time.

    There is nothing in the workspace or the record that already answers this --
    the seed, the model, the pack hash all say how the iteration ran, not why it was
    run -- so it is an optional free-text note rather than something derived."""
    if not isinstance(note, str) or not note.strip():
        return []
    return [f"**What this iteration tests:** {note.strip()}", ""]


def write(benchmark: dict, iteration_name: str, out_path: Path) -> Path:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(render(benchmark, iteration_name), encoding="utf-8")
    return out_path


def results_dir(skill: Path, pack: Path | None = None) -> Path:
    return _results(skill, pack)[0]


def _results(skill: Path, pack: Path | None) -> tuple[Path, Path]:
    """The results directory and the tree it must stay inside: ``<skill>/evals/results``
    inside the skill, or ``<pack>/results`` inside an external pack."""
    if pack is None:
        return skill / RESULTS_DIR, skill
    return pack / RESULTS_DIR.name, pack


def results_path(skill: Path, iteration_name: str, pack: Path | None = None) -> Path:
    return _results(skill, pack)[0] / f"{iteration_name}.md"


def summary_path(skill: Path, iteration_name: str, pack: Path | None = None) -> Path:
    return _results(skill, pack)[0] / f"{iteration_name}.json"


def _resolve_write_path(
    skill: Path, iteration_name: str, suffix: str, pack: Path | None = None
) -> Path:
    """The one write path into the target skill, shared by every writer that lands
    in ``evals/results/``. The target is someone's source tree and the proposed
    change to it is a human action at a gate, so this refuses anything that is not
    a file directly under ``evals/results/`` -- including the case where that
    directory is a link out of the skill entirely.
    """
    results, boundary = _results(skill, pack)
    allowed = results.resolve()
    if not allowed.is_relative_to(boundary.resolve()):
        raise SkillEvalError(f"{results} does not stay inside {boundary}; refusing to write")
    for part in (results, results.parent):
        if part.exists() and not part.is_dir():
            raise SkillEvalError(f"{part} is not a directory; refusing to write")
    path = results / f"{iteration_name}{suffix}"
    if path.parent.exists() and path.resolve().parent != allowed:
        raise SkillEvalError(f"refusing to write outside {allowed}")
    if path.name != f"{iteration_name}{suffix}" or "/" in iteration_name:
        raise SkillEvalError(f"{iteration_name!r} is not an iteration name")
    return path


def write_results(
    skill: Path, iteration_name: str, benchmark: dict, pack: Path | None = None
) -> Path:
    """The harness's only write path into the target skill's committed prose.

    Everything else the harness produces lands in the sibling workspace.
    """
    path = _resolve_write_path(skill, iteration_name, ".md", pack)
    return write(benchmark, iteration_name, path)


def summary_slice(benchmark: dict, iteration_name: str) -> dict:
    """The run_summary and per-check numbers, and nothing built to render a trend
    from them -- committing the honest slice is the whole job. Comparability is
    keyed on the pack hash and the baseline arm: either changing means a later
    reader is comparing two different experiments, so both travel with the slice
    rather than being left for the reader to notice missing.
    """
    provenance = benchmark.get("provenance") or {}
    cases = {
        case_name: {
            config: {
                "passed": run.get("passed"),
                "failed": run.get("failed"),
                "total": run.get("total"),
                "pass_rate": run.get("pass_rate"),
                "checks": run.get("checks", []),
            }
            for config, run in runs.items()
        }
        for case_name, runs in benchmark.get("cases", {}).items()
    }
    return {
        "iteration": iteration_name,
        "pack_hash": provenance.get("pack_hash"),
        "baseline": benchmark.get("baseline"),
        "run_summary": benchmark.get("run_summary", {}),
        "cases": cases,
        "cases_incomplete": benchmark.get("cases_incomplete", []),
    }


def write_summary(
    skill: Path, iteration_name: str, benchmark: dict, pack: Path | None = None
) -> Path:
    """``iteration-N.json`` beside ``iteration-N.md`` -- the same write path, the
    same target, the same gate; only the shape of what lands there differs."""
    path = _resolve_write_path(skill, iteration_name, ".json", pack)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(summary_slice(benchmark, iteration_name), indent=2) + "\n"
    path.write_text(payload, encoding="utf-8")
    return path


_ITERATION_SUMMARY = re.compile(r"^iteration-(\d+)\.json$")


def latest_summary(
    skill: Path, before: int | None = None, pack: Path | None = None
) -> dict | None:
    """The most recently committed ``iteration-N.json`` for this skill, or ``None``.

    Read off disk rather than tracked anywhere, because the spend estimate this
    feeds has to survive a fresh checkout: nothing in the workspace says which
    iteration came last, only what the target skill has committed. ``before``
    excludes the iteration about to run and anything numbered after it, so a
    resume of iteration N never sources an estimate from N itself.
    """
    results_dir = _results(skill, pack)[0]
    if not results_dir.is_dir():
        return None
    numbered = []
    for path in results_dir.glob("iteration-*.json"):
        match = _ITERATION_SUMMARY.match(path.name)
        if not match:
            continue
        number = int(match.group(1))
        if before is not None and number >= before:
            continue
        numbered.append((number, path))
    if not numbered:
        return None
    _, path = max(numbered, key=lambda pair: pair[0])
    try:
        parsed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return parsed if isinstance(parsed, dict) else None


def mean_runner_tokens(summary: dict) -> float | None:
    """One iteration's mean tokens per run, averaged over whichever arms it carries.

    ``run_summary[config]["tokens"]["mean"]`` is already a mean per run of that
    arm, pooled the same way whether it was with_skill or a baseline -- averaging
    across arms gives one representative figure for "a run", which is what a
    preflight estimate needs before it knows which arm any given run will draw.
    """
    run_summary = summary.get("run_summary") if isinstance(summary, dict) else None
    if not isinstance(run_summary, dict):
        return None
    means = [
        block["tokens"]["mean"]
        for config, block in run_summary.items()
        if config != "delta"
        and isinstance(block, dict)
        and isinstance(block.get("tokens"), dict)
        and isinstance(block["tokens"].get("mean"), (int, float))
    ]
    return statistics.mean(means) if means else None


def _provenance(provenance: dict | None) -> list[str]:
    lines = ["## Provenance", ""]
    if not provenance:
        return lines + ["No provenance was recorded for this iteration.", ""]
    lines += ["| Field | Value |", "| --- | --- |"]
    ordered = [k for k in PROVENANCE_ORDER if k in provenance]
    ordered += [k for k in provenance if k not in PROVENANCE_ORDER and k not in RESULTS_EXCLUDED]
    for field in ordered:
        lines.append(f"| {field} | {_cell(provenance[field])} |")
    return lines + [""]


def _resume(command: object) -> list[str]:
    if not isinstance(command, str):
        return []
    return [
        f"**Resume:** `{command}` re-runs the failed runs and re-judges the failed pairs. "
        "It is refused once the skill, the eval pack, the snapshot or the runner settings "
        "change.",
        "",
    ]


CELL_FORMAT = {"tokens": ",.0f"}
"""Tokens are whole by nature; printing a stat block's raw round(...,4) mean shows
four decimal places of precision the count never had. Pass rate and time keep
their own formatting -- a ratio and a duration are meaningfully fractional."""


def _summary(benchmark: dict) -> list[str]:
    summary = benchmark["run_summary"]
    baseline = benchmark.get("baseline")
    lines = ["## Summary", ""]
    if "old_skill" in summary:
        lines += [
            "_old_skill is the snapshot taken before the last accepted diff._", "",
        ]
    lines += ["| Configuration | Pass rate | Time (s) | Tokens |", "| --- | --- | --- | --- |"]
    for config, stats in summary.items():
        if config == "delta":
            continue
        cells = []
        for metric in METRICS:
            block = stats.get(metric)
            cells.append(_stat_cell(block, metric) if block else "—")
        lines.append(f"| {config} | {cells[0]} | {cells[1]} | {cells[2]} |")

    delta = summary.get("delta")
    if delta:
        rendered = ", ".join(
            f"{metric} {value:{DELTA_FORMAT.get(metric, DEFAULT_FORMAT)}}"
            for metric, value in delta.items()
        )
        caption = _delta_caption(benchmark)
        lines += ["", f"**Delta (with_skill − {baseline}):** {rendered}", "", caption]
    return lines + [""]


def _stat_cell(block: dict, metric: str) -> str:
    fmt = CELL_FORMAT.get(metric)
    mean = f"{block['mean']:{fmt}}" if fmt else block["mean"]
    stddev = f"{block['stddev']:{fmt}}" if fmt else block["stddev"]
    return f"{mean} (±{stddev}, n={block['n']})"


def _delta_caption(benchmark: dict) -> str:
    """What the delta above can and cannot resolve, stated beside it rather than
    as a confidence interval: three case-level pairs cannot reach significance by a
    sign test, and pooling to nine treats runs within a case as independent when
    they are not. What is honest instead is the sample it rests on, and -- when the
    record carries more than one run of an arm -- the spread already visible in
    runs of identical content, which is what an A/A pack measures on purpose."""
    cases = benchmark.get("cases") or {}
    n_cases = len(cases)
    run_lengths = [
        len(run["per_run"])
        for case in cases.values()
        for run in case.values()
        if run.get("per_run")
    ]
    n_runs = max(run_lengths, default=1)
    framing = (
        f"measured over {n_cases} case{'' if n_cases == 1 else 's'} "
        f"× {n_runs} run{'' if n_runs == 1 else 's'}"
    )
    unjudged = benchmark.get("pairs_unjudged") or 0
    if unjudged:
        framing += (
            f"; {unjudged} pair{' is' if unjudged == 1 else 's are'} left out because "
            "judging failed"
        )
    spread = _run_to_run_spread(benchmark)
    if spread is None:
        return f"*{framing}.*"
    return (
        f"*{framing}. Run-to-run spread observed this iteration on identical content "
        f"(same arm, repeated): pass_rate ±{spread:.4f} -- see the A/A recipe in "
        "WORKFLOW.md to measure your own pack's floor.*"
    )


def _run_to_run_spread(benchmark: dict) -> float | None:
    """The largest run-to-run spread seen within any one case's one arm.

    Pooled across cases this conflates two different things: how much a single
    case's repeated runs wobble on identical content, and how much cases differ
    from each other in difficulty. Two perfectly reproducible cases -- one that
    always scores 1.0, one that always scores 0.0 -- pool to a spread of 0.5 with
    zero actual run-to-run noise in either, which is exactly the number this
    caption exists to keep an operator from mistaking for the floor. Computed per
    case per arm instead, and only the largest reported, since a mixed set of
    cases only some of which repeat is still bounded by whichever one wobbles most.
    """
    cases = benchmark.get("cases") or {}
    spreads = []
    for config in ("with_skill", benchmark.get("baseline")):
        if not config:
            continue
        for case in cases.values():
            values = [entry["pass_rate"] for entry in (case.get(config, {}).get("per_run") or [])]
            if len(values) > 1:
                spreads.append(statistics.pstdev(values))
    return round(max(spreads), 4) if spreads else None


def _regressions(benchmark: dict) -> list[str]:
    """Whether this change hurt anything, read straight off the checks rather than
    a seventeen-row scan. Raw fractions rather than a threshold, because a one-run
    gap at n=3 is noise and the fraction says so on its own -- a threshold would
    only give the line a confidence it cannot back."""
    baseline = benchmark.get("baseline")
    if not baseline:
        return []
    regressions: list[str] = []
    gains: list[str] = []
    for case_name, runs in benchmark.get("cases", {}).items():
        skill_checks = runs.get("with_skill", {}).get("checks")
        base_checks = runs.get(baseline, {}).get("checks")
        if not skill_checks or not base_checks:
            continue
        base_by_key = {(c["text"], c["occurrence"]): c for c in base_checks}
        for check in skill_checks:
            base = base_by_key.get((check["text"], check["occurrence"]))
            if base is None:
                continue
            compare = check["passed"] * base["total"] - base["passed"] * check["total"]
            if compare == 0:
                continue
            line = (
                f"- `{case_name}` — {_cell(check['text'])}: "
                f"{check['passed']}/{check['total']} vs {base['passed']}/{base['total']}"
            )
            (regressions if compare < 0 else gains).append(line)
    if not regressions and not gains:
        return []
    lines = ["## Regressions and gains", ""]
    if regressions:
        lines += ["with_skill scored below baseline:", ""] + regressions + [""]
    if gains:
        lines += ["with_skill scored above baseline:", ""] + gains + [""]
    return lines


def _per_case(benchmark: dict) -> list[str]:
    lines = ["## Per case", "", "| Case | Configuration | Passed | Failed | Runs |",
             "| --- | --- | --- | --- | --- |"]
    for case_name, runs in benchmark["cases"].items():
        for config in _ordered_configs(runs):
            run = runs[config]
            lines.append(
                f"| {case_name} | {config} | {run['passed']} | {run['failed']} | {_runs(run)} |"
            )
    return lines + [""]


def _ordered_configs(configs) -> list[str]:
    """``with_skill`` before the baseline, every time -- a case's own dict order
    follows whichever run happened to be first in its manifest, and that flips
    between cases, which read as the table losing its own convention row to row."""
    return [c for c in CONFIGS if c in configs] + [c for c in configs if c not in CONFIGS]


def _runs(run: dict) -> str:
    """Each run's own score, so a bimodal case cannot read as a middling one.

    An arm of 0/6, 3/6 and 5/6 pools to the same 0.4444 as three runs that each got half
    of it, and the first wants a run that never started looked at while the second wants
    the guidance sharpened. The denominator is in the cell because runs of one case do
    not always carry the same number of checks, and 2/2 beside 5/8 would otherwise read
    as the run that aced it.
    """
    per_run = run.get("per_run") or []
    if not per_run:
        return "-"
    return ", ".join(f"{entry['passed']}/{entry['total']}" for entry in per_run)


def _per_check(benchmark: dict) -> list[str]:
    """Each graded thing under its own text, one row per case and clause.

    The per-case numbers say how many checks held; only this table says which, and it is
    the committed answer to "did this clause hold across iterations" -- the judge's
    per-run reasoning stays in the workspace, which is not committed. A benchmark
    aggregated before checks were recorded has none, and gets no empty section.

    Rows are matched across arms by text and occurrence, because two checks can share a
    text -- a needle searched in the transcript and again in the outputs -- and each
    deserves its own row rather than the first one's."""
    cases = {}
    for case_name, runs in benchmark["cases"].items():
        arms = {
            config: {(c["text"], c["occurrence"]): c for c in run["checks"]}
            for config, run in runs.items()
            if run.get("checks")
        }
        if arms:
            cases[case_name] = arms
    if not cases:
        return []
    seen: list[str] = []
    for arms in cases.values():
        seen += [config for config in arms if config not in seen]
    configs = _ordered_configs(seen)
    lines = ["## Per check", "", "| Case | Check | " + " | ".join(configs) + " |",
             "| --- | --- |" + " --- |" * len(configs)]
    for case_name, arms in cases.items():
        keys: list[tuple] = []
        for keyed in arms.values():
            keys += [key for key in keyed if key not in keys]
        for text, occurrence in keys:
            cells = []
            for config in configs:
                found = arms.get(config, {}).get((text, occurrence))
                cells.append(f"{found['passed']}/{found['total']}" if found else "-")
            lines.append(f"| {case_name} | {_cell(text)} | " + " | ".join(cells) + " |")
    return lines + [""]


def _activation(activation: object) -> list[str]:
    """How many runs of each arm loaded the skill, so a with-skill arm that mostly
    never loaded it is read before its delta is believed."""
    if not isinstance(activation, dict) or not activation:
        return []
    lines = ["## Skill activation", "", "| Case | Configuration | Loaded | Not loaded | Unknown |",
             "| --- | --- | --- | --- | --- |"]
    for case_name, configs in activation.items():
        for config in _ordered_configs(configs):
            values = configs[config]
            lines.append(
                f"| {case_name} | {config} | {sum(v is True for v in values)} "
                f"| {sum(v is False for v in values)} | {sum(v is None for v in values)} |"
            )
    return lines + [""]


def _incomplete(benchmark: dict) -> list[str]:
    incomplete = benchmark.get("cases_incomplete") or []
    if not incomplete:
        return []
    inconclusive = set(benchmark.get("cases_inconclusive") or [])
    intro = (
        "These cases did not complete, or no with-skill run loaded the skill, "
        "and are not counted above:"
        if inconclusive
        else "These cases did not complete and are not counted above:"
    )
    return ["## Excluded from the aggregate", "", intro, ""] + [
        f"- `{name}`: no with-skill run loaded the skill." if name in inconclusive
        else f"- `{name}`"
        for name in incomplete
    ] + [""]


def _cell(value) -> str:
    """One table cell. Provenance values include adapter and judge text, which
    arrives with whatever punctuation the runtime used, and an unescaped pipe in a
    markdown table silently splits the row."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        rendered = ", ".join(f"{k}: {_stat(v)}" for k, v in value.items())
        return rendered if value else "none"
    if isinstance(value, list):
        rendered = ", ".join(_cell(v) for v in value)
        return rendered if value else "none"
    return str(value).replace("|", "\\|").replace("\n", " ")


def _stat(value) -> str:
    if isinstance(value, dict) and "pass_rate" in value:
        return f"{value['pass_rate']} ({value.get('passed')}/{value.get('total')})"
    return _cell(value)
