"""Ported from the aggregator this harness grew out of, minus the legacy fallback."""

import json

import pytest

from skill_eval import benchmark


def write_run(
    case_dir, run_name, passed, failed, duration_ms=None, tokens=None, judge=None, judged=True
):
    """``judge`` is the verdict on ``expected_output``; None writes a judging that graded
    no criterion, so the run scores on its mechanical assertions. ``judged=False`` writes
    no judging at all, which is what a failed judging call leaves behind."""
    run_dir = case_dir / run_name
    run_dir.mkdir(parents=True)
    results = (
        [{"text": f"a{i}", "passed": True, "evidence": "e"} for i in range(passed)]
        + [{"text": f"f{i}", "passed": False, "evidence": "e"} for i in range(failed)]
    )
    (run_dir / "grading.json").write_text(
        json.dumps({"assertion_results": results}), encoding="utf-8"
    )
    if judged:
        verdicts = [] if judge is None else [
            {"text": "expected_output", "passed": judge, "evidence": "e"}
        ]
        (run_dir / "judge_grading.json").write_text(
            json.dumps({"assertion_results": verdicts}), encoding="utf-8"
        )
    if duration_ms is not None:
        (run_dir / "timing.json").write_text(
            json.dumps({"duration_ms": duration_ms, "total_tokens": tokens}), encoding="utf-8"
        )


def write_manifest(case_dir, slug, arms):
    (case_dir / "manifest.json").write_text(
        json.dumps({"slug": slug, **arms}), encoding="utf-8"
    )


@pytest.fixture
def iteration(tmp_path):
    directory = tmp_path / "iteration-1"
    directory.mkdir(parents=True)
    return directory


def build_two_cases(iteration):
    case1 = iteration / "eval-1"
    case2 = iteration / "eval-2"
    write_run(case1, "run-1", 4, 0, duration_ms=40000, tokens=4000, judge=True)
    write_run(case1, "run-2", 1, 3, duration_ms=30000, tokens=2000, judge=False)
    write_manifest(case1, "happy-path", {"run-1": "with_skill", "run-2": "without_skill"})
    write_run(case2, "run-1", 2, 2, duration_ms=50000, tokens=5000, judge=True)
    write_run(case2, "run-2", 2, 2, duration_ms=30000, tokens=3000, judge=True)
    write_manifest(case2, "edge-case", {"run-1": "with_skill", "run-2": "without_skill"})


def test_merges_mechanical_and_judge_results(iteration):
    build_two_cases(iteration)
    happy = benchmark.aggregate(iteration)["cases"]["happy-path"]
    assert happy["with_skill"]["passed"] == 5
    assert happy["with_skill"]["total"] == 5
    assert happy["without_skill"]["passed"] == 1
    assert happy["without_skill"]["failed"] == 4


def test_computes_summary_and_delta(iteration):
    build_two_cases(iteration)
    summary = benchmark.aggregate(iteration)["run_summary"]
    assert summary["with_skill"]["pass_rate"]["mean"] == 0.8
    assert summary["without_skill"]["pass_rate"]["mean"] == 0.4
    assert summary["delta"]["pass_rate"] == 0.4
    assert summary["delta"]["time_seconds"] == 15.0
    assert summary["delta"]["tokens"] == 2000
    assert summary["with_skill"]["pass_rate"]["stddev"] > 0


def test_old_skill_is_used_as_baseline(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 3, 1)
    write_run(case, "run-2", 2, 2)
    write_manifest(case, "happy-path", {"run-1": "with_skill", "run-2": "old_skill"})
    result = benchmark.aggregate(iteration)
    assert result["baseline"] == "old_skill"
    assert result["run_summary"]["delta"]["pass_rate"] == 0.25


def test_manifest_maps_neutral_run_dirs_and_slug(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 3, 1)
    write_run(case, "run-2", 1, 3)
    write_manifest(case, "happy-path", {"run-1": "without_skill", "run-2": "with_skill"})
    result = benchmark.aggregate(iteration)
    assert "eval-1" not in result["cases"]
    assert result["cases"]["happy-path"]["with_skill"]["passed"] == 1
    assert result["cases"]["happy-path"]["without_skill"]["passed"] == 3
    assert result["baseline"] == "without_skill"


def test_case_without_a_manifest_is_incomplete_not_a_zero(iteration):
    build_two_cases(iteration)
    unfinished = iteration / "eval-3"
    write_run(unfinished, "run-1", 0, 4)
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-3"]
    assert "eval-3" not in result["cases"]
    assert result["run_summary"]["with_skill"]["pass_rate"]["mean"] == 0.8


def test_missing_timing_leaves_time_stats_none(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 1, 0)
    write_run(case, "run-2", 1, 0)
    write_manifest(case, "happy-path", {"run-1": "with_skill", "run-2": "without_skill"})
    summary = benchmark.aggregate(iteration)["run_summary"]
    assert summary["with_skill"]["time_seconds"] is None


def test_a_case_missing_one_of_its_declared_arms_is_incomplete(iteration):
    build_two_cases(iteration)
    half = iteration / "eval-3"
    write_run(half, "run-1", 4, 0)
    write_manifest(half, "half-run", {"run-1": "with_skill", "run-2": "without_skill"})
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-3"]
    assert "half-run" not in result["cases"]
    assert result["run_summary"]["with_skill"]["pass_rate"]["mean"] == 0.8


def test_a_run_with_no_assertions_does_not_count_as_a_run(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 0, 0, duration_ms=800, tokens=12)
    write_run(case, "run-2", 2, 2, duration_ms=40000, tokens=4000)
    write_manifest(case, "happy-path", {"run-1": "with_skill", "run-2": "without_skill"})
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-1"]
    assert result["cases"] == {}


def test_a_corrupt_file_costs_one_case_not_the_iteration(iteration):
    build_two_cases(iteration)
    (iteration / "eval-1" / "run-1" / "grading.json").write_text("{ truncated", encoding="utf-8")
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-1"]
    assert "edge-case" in result["cases"]


def test_a_case_directory_the_harness_does_not_recognise_is_still_named(iteration):
    build_two_cases(iteration)
    (iteration / "eval-1-retry").mkdir()
    assert benchmark.aggregate(iteration)["cases_incomplete"] == ["eval-1-retry"]


def test_two_cases_sharing_a_slug_both_survive(iteration):
    for case_id in (1, 2):
        case = iteration / f"eval-{case_id}"
        write_run(case, "run-1", 1, 0)
        write_manifest(case, "same", {"run-1": "with_skill"})
    cases = benchmark.aggregate(iteration)["cases"]
    assert sorted(cases) == ["same", "same (eval-2)"]


def test_cases_are_ordered_numerically(iteration):
    for case_id in (10, 2):
        case = iteration / f"eval-{case_id}"
        write_run(case, "run-1", 1, 0)
        write_manifest(case, f"case-{case_id}", {"run-1": "with_skill"})
    assert list(benchmark.aggregate(iteration)["cases"]) == ["case-2", "case-10"]


def test_empty_iteration_aggregates_to_nothing(iteration):
    result = benchmark.aggregate(iteration)
    assert result["cases"] == {}
    assert result["baseline"] is None


def test_write_lands_benchmark_json(iteration):
    build_two_cases(iteration)
    path = benchmark.write(iteration, benchmark.aggregate(iteration))
    assert path == iteration / "benchmark.json"
    assert json.loads(path.read_text(encoding="utf-8"))["baseline"] == "without_skill"


def accounted_for(iteration, result):
    """Every eval-* entry on disk is either scored or named as incomplete."""
    on_disk = {p.name for p in iteration.glob("eval-*")}
    return len(result["cases"]) + len(result["cases_incomplete"]) == len(on_disk)


def test_cases_comparing_different_arms_are_not_averaged_together(iteration):
    build_two_cases(iteration)
    lone = iteration / "eval-3"
    write_run(lone, "run-1", 4, 0)
    write_manifest(lone, "lone-arm", {"run-1": "with_skill"})

    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-3"]
    assert "lone-arm" not in result["cases"]
    assert result["run_summary"]["with_skill"]["pass_rate"]["n"] == 2
    assert result["run_summary"]["without_skill"]["pass_rate"]["n"] == 2
    assert accounted_for(iteration, result)


def test_a_metric_missing_from_one_arm_yields_no_delta_for_it(iteration):
    case1 = iteration / "eval-1"
    write_run(case1, "run-1", 2, 0, duration_ms=1000, tokens=100)
    write_run(case1, "run-2", 1, 1, duration_ms=9000, tokens=900)
    write_manifest(case1, "one", {"run-1": "with_skill", "run-2": "without_skill"})
    case2 = iteration / "eval-2"
    write_run(case2, "run-1", 2, 0, duration_ms=1000, tokens=100)
    write_run(case2, "run-2", 1, 1)
    write_manifest(case2, "two", {"run-1": "with_skill", "run-2": "without_skill"})

    summary = benchmark.aggregate(iteration)["run_summary"]
    assert summary["with_skill"]["time_seconds"]["n"] == 2
    assert summary["without_skill"]["time_seconds"]["n"] == 1
    assert "time_seconds" not in summary["delta"]
    assert summary["delta"]["pass_rate"] == 0.5


@pytest.mark.parametrize("payload", ["5", "null", '{"assertion_results": null}', '"text"'])
def test_a_grading_of_the_wrong_shape_costs_one_case_not_the_iteration(iteration, payload):
    build_two_cases(iteration)
    (iteration / "eval-1" / "run-1" / "grading.json").write_text(payload, encoding="utf-8")
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-1"]
    assert "edge-case" in result["cases"]
    assert accounted_for(iteration, result)


def test_a_run_directory_the_manifest_never_named_makes_the_case_incomplete(iteration):
    build_two_cases(iteration)
    write_run(iteration / "eval-1", "run-3", 4, 0)
    result = benchmark.aggregate(iteration)
    assert result["cases_incomplete"] == ["eval-1"]
    assert accounted_for(iteration, result)


def test_a_slug_that_collides_with_a_disambiguated_slug_still_survives(iteration):
    for case_id, slug in ((5, "bar"), (7, "bar (eval-9)"), (9, "bar")):
        case = iteration / f"eval-{case_id}"
        write_run(case, "run-1", 1, 0)
        write_manifest(case, slug, {"run-1": "with_skill"})
    result = benchmark.aggregate(iteration)
    assert len(result["cases"]) == 3
    assert accounted_for(iteration, result)


def test_a_manifest_slug_that_is_not_a_string_falls_back_to_the_directory(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 1, 0)
    (case / "manifest.json").write_text(
        json.dumps({"slug": ["not", "a", "string"], "run-1": "with_skill"}), encoding="utf-8"
    )
    assert list(benchmark.aggregate(iteration)["cases"]) == ["eval-1"]


def test_a_manifest_key_that_is_not_a_run_is_ignored(iteration):
    case = iteration / "eval-1"
    write_run(case, "run-1", 1, 0)
    (case / "manifest.json").write_text(
        json.dumps({"run-1": "with_skill", "slug": "without_skill"}), encoding="utf-8"
    )
    cases = benchmark.aggregate(iteration)["cases"]
    assert [list(runs) for runs in cases.values()] == [["with_skill"]]


def test_a_file_named_like_a_case_is_named_not_ignored(iteration):
    build_two_cases(iteration)
    (iteration / "eval-9").write_text("stray\n", encoding="utf-8")
    result = benchmark.aggregate(iteration)
    assert "eval-9" in result["cases_incomplete"]
    assert accounted_for(iteration, result)


def test_a_run_recorded_as_failed_is_not_a_score(tmp_path):
    """A timed-out arm otherwise contributes a near-zero pass rate, a duration equal
    to the timeout and no tokens, so the skill is published as worse, slower and
    cheaper on the strength of a run that never happened."""
    iteration = tmp_path / "iteration-1"
    case = iteration / "eval-1"
    write_run(case, "run-1", 0, 4, duration_ms=900000, tokens=0)
    write_run(case, "run-2", 4, 0, duration_ms=12000, tokens=3000)
    (case / "run-1" / "timing.json").write_text(
        json.dumps({"duration_ms": 900000, "total_tokens": 0, "failure": "timed out after 900s"}),
        encoding="utf-8",
    )
    write_manifest(case, "release-note", {"run-1": "with_skill", "run-2": "without_skill"})

    result = benchmark.aggregate(iteration)

    assert result["cases"] == {}
    assert result["cases_incomplete"] == ["eval-1"]
    assert "delta" not in result["run_summary"]


def test_a_timing_file_that_cannot_be_read_is_not_a_score_either(tmp_path):
    iteration = tmp_path / "iteration-1"
    case = iteration / "eval-1"
    write_run(case, "run-1", 4, 0, duration_ms=1000, tokens=100)
    (case / "run-1" / "timing.json").write_text("{not json", encoding="utf-8")
    write_manifest(case, "release-note", {"run-1": "with_skill"})

    assert benchmark.aggregate(iteration)["cases_incomplete"] == ["eval-1"]


def make_case(iteration, name, slug, arms, scores):
    """One case whose runs are named and scored explicitly. ``scores`` is keyed by run
    name and holds ``(passed, failed)``."""
    case_dir = iteration / name
    case_dir.mkdir(parents=True)
    for run_name, (passed, failed) in scores.items():
        write_run(case_dir, run_name, passed, failed, duration_ms=1000, tokens=100)
    write_manifest(case_dir, slug, arms)
    return case_dir


def test_an_arm_run_more_than_once_pools_its_assertions(iteration):
    make_case(
        iteration,
        "eval-1",
        "repeated",
        {"run-1": "with_skill", "run-2": "without_skill",
         "run-3": "without_skill", "run-4": "with_skill"},
        {"run-1": (2, 0), "run-2": (1, 1), "run-3": (0, 2), "run-4": (1, 1)},
    )

    result = benchmark.aggregate(iteration)
    block = result["cases"]["repeated"]

    assert block["with_skill"] == {
        "passed": 3, "failed": 1, "total": 4, "pass_rate": 0.75,
        "duration_ms": 1000, "total_tokens": 100, "runs": 2,
        "per_run": [
            {"passed": 2, "total": 2, "pass_rate": 1.0},
            {"passed": 1, "total": 2, "pass_rate": 0.5},
        ],
        "checks": [
            {"text": "a0", "occurrence": 0, "passed": 2, "total": 2},
            {"text": "a1", "occurrence": 0, "passed": 1, "total": 1},
            {"text": "f0", "occurrence": 0, "passed": 0, "total": 1},
        ],
    }
    assert block["without_skill"]["pass_rate"] == 0.25
    assert [entry["pass_rate"] for entry in block["without_skill"]["per_run"]] == [0.5, 0.0]
    assert result["run_summary"]["delta"]["pass_rate"] == 0.5


def test_one_unusable_run_takes_its_pair_and_leaves_the_rest_of_the_case(iteration):
    """Runs are paired by position across the arms, so an unusable run costs the pair.
    Both arms lose the same position, which is what keeps the comparison symmetric --
    the thing this module refuses is scoring one arm over fewer runs than the other,
    and dropping a position from both is not that."""
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    write_run(case_dir, "run-1", 2, 0, duration_ms=1000, tokens=100)
    write_run(case_dir, "run-2", 1, 1, duration_ms=1000, tokens=100)
    write_run(case_dir, "run-3", 1, 1, duration_ms=1000, tokens=100)
    (case_dir / "run-4").mkdir()
    write_manifest(case_dir, "repeated", {
        "run-1": "with_skill", "run-2": "without_skill",
        "run-3": "without_skill", "run-4": "with_skill",
    })

    result = benchmark.aggregate(iteration)
    block = result["cases"]["repeated"]

    assert result["cases_incomplete"] == []
    assert block["with_skill"]["runs"] == 1 and block["without_skill"]["runs"] == 1
    assert block["with_skill"]["pass_rate"] == 1.0
    assert block["without_skill"]["pass_rate"] == 0.5


def test_a_case_whose_every_pair_is_unusable_is_still_refused(iteration):
    """Losing the pair rather than the case is not the same as scoring nothing. With
    no position both arms can score there is no comparison left to report."""
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    write_run(case_dir, "run-1", 2, 0, duration_ms=1000, tokens=100)
    (case_dir / "run-2").mkdir()
    write_manifest(case_dir, "repeated", {"run-1": "with_skill", "run-2": "without_skill"})

    result = benchmark.aggregate(iteration)

    assert result["cases"] == {}
    assert result["cases_incomplete"] == ["eval-1"]


def test_an_unjudged_pair_does_not_discard_the_pairs_that_were_judged(iteration):
    """The defect this pairing was written for, in the shape it actually arrived in.

    A judge that self-corrected mid-reply emitted two verdicts, which the anti-injection
    check refuses on purpose, and one such reply out of three took a whole case out of a
    real benchmark along with the two pairs that had been judged cleanly.
    """
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    # No mechanical assertions, which is the ordinary shape for a case graded on
    # expected_output alone: with no verdict written, such a run has nothing to score.
    for name, judged in (
        ("run-1", True), ("run-2", False),
        ("run-3", True), ("run-4", False),
        ("run-5", None), ("run-6", None),
    ):
        write_run(
            case_dir, name, 0, 0, duration_ms=1000, tokens=100, judge=judged,
            judged=judged is not None,
        )
    write_manifest(case_dir, "three-pairs", {
        "run-1": "with_skill", "run-2": "without_skill",
        "run-3": "with_skill", "run-4": "without_skill",
        "run-5": "with_skill", "run-6": "without_skill",
    })

    result = benchmark.aggregate(iteration)
    block = result["cases"]["three-pairs"]

    assert result["cases_incomplete"] == []
    assert result["pairs_unjudged"] == 1
    assert block["with_skill"]["runs"] == 2, "the two judged pairs were thrown away"
    assert block["without_skill"]["runs"] == 2
    assert block["with_skill"]["pass_rate"] == 1.0
    assert block["without_skill"]["pass_rate"] == 0.0


def test_a_case_run_a_different_number_of_times_does_not_join_the_average(iteration):
    """Two runs of one arm against one of the other is not the same experiment, and
    averaging it in would move the mean by whichever arm got the extra draw."""
    make_case(
        iteration, "eval-1", "even",
        {"run-1": "with_skill", "run-2": "without_skill",
         "run-3": "without_skill", "run-4": "with_skill"},
        {"run-1": (2, 0), "run-2": (1, 1), "run-3": (1, 1), "run-4": (2, 0)},
    )
    make_case(
        iteration, "eval-2", "even-too",
        {"run-1": "without_skill", "run-2": "with_skill",
         "run-3": "with_skill", "run-4": "without_skill"},
        {"run-1": (1, 1), "run-2": (2, 0), "run-3": (2, 0), "run-4": (1, 1)},
    )
    make_case(
        iteration, "eval-3", "lopsided",
        {"run-1": "with_skill", "run-2": "without_skill", "run-3": "with_skill"},
        {"run-1": (2, 0), "run-2": (0, 2), "run-3": (2, 0)},
    )

    result = benchmark.aggregate(iteration)

    assert sorted(result["cases"]) == ["even", "even-too"]
    assert result["cases_incomplete"] == ["eval-3"]


def test_a_bimodal_arm_is_not_reported_as_a_middling_one(iteration):
    """An arm of 0.0 and 1.0 pools to the same rate as two runs that each got half, and
    the two want opposite fixes: measured on an A/A run, one baseline run scored 0 of 6
    by stopping to ask permission to run a command while its siblings scored 3 and 5.
    """
    make_case(
        iteration,
        "eval-1",
        "bimodal",
        {"run-1": "with_skill", "run-2": "with_skill"},
        {"run-1": (0, 2), "run-2": (2, 0)},
    )

    block = benchmark.aggregate(iteration)["cases"]["bimodal"]["with_skill"]

    assert block["pass_rate"] == 0.5
    assert block["per_run"] == [
        {"passed": 0, "total": 2, "pass_rate": 0.0},
        {"passed": 2, "total": 2, "pass_rate": 1.0},
    ]


def test_a_pair_whose_judging_failed_is_not_scored_on_its_mechanical_checks(iteration):
    """Scoring it on its mechanical assertions alone put a number into the delta that
    no criterion supported (#41)."""
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    write_run(case_dir, "run-1", 1, 1, duration_ms=1000, tokens=100, judge=False)
    write_run(case_dir, "run-2", 1, 1, duration_ms=1000, tokens=100, judge=False)
    write_run(case_dir, "run-3", 2, 0, duration_ms=1000, tokens=100, judged=False)
    write_run(case_dir, "run-4", 0, 2, duration_ms=1000, tokens=100, judged=False)
    write_manifest(case_dir, "unjudged-pair", {
        "run-1": "with_skill", "run-2": "without_skill",
        "run-3": "with_skill", "run-4": "without_skill",
    })

    result = benchmark.aggregate(iteration)
    block = result["cases"]["unjudged-pair"]["with_skill"]

    assert block["per_run"] == [{"passed": 1, "total": 3, "pass_rate": 0.3333}]
    assert result["pairs_unjudged"] == 1


def test_a_case_whose_judging_all_failed_publishes_no_delta(iteration):
    """Iteration 23 of a real pack: every judging call failed through an outage, and the
    report published a delta of -0.25 with no criterion graded (#41)."""
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    arms = {}
    for index in range(1, 11):
        name = f"run-{index}"
        write_run(case_dir, name, 0 if index == 1 else 1, 1 if index == 1 else 0,
                  duration_ms=1000, tokens=100, judged=False)
        arms[name] = "with_skill" if index % 2 else "old_skill"
    write_manifest(case_dir, "prose-only-drift-minor", arms)

    result = benchmark.aggregate(iteration)

    assert result["cases"] == {}
    assert result["cases_incomplete"] == ["eval-1"]
    assert "delta" not in result["run_summary"]
    assert result["pairs_unjudged"] == 5


def test_each_check_is_pooled_under_its_own_text(iteration):
    """The per-case numbers say how many checks held; ``checks`` says which."""
    case_dir = iteration / "eval-1"
    case_dir.mkdir(parents=True)
    write_run(case_dir, "run-1", 1, 1, duration_ms=1000, tokens=100, judge=True)
    write_run(case_dir, "run-2", 1, 1, duration_ms=1000, tokens=100, judge=True)
    write_run(case_dir, "run-3", 1, 1, duration_ms=1000, tokens=100, judge=False)
    write_run(case_dir, "run-4", 1, 1, duration_ms=1000, tokens=100, judge=False)
    write_manifest(case_dir, "tracked-clause", {
        "run-1": "with_skill", "run-2": "without_skill",
        "run-3": "with_skill", "run-4": "without_skill",
    })

    block = benchmark.aggregate(iteration)["cases"]["tracked-clause"]["with_skill"]

    assert block["checks"] == [
        {"text": "a0", "occurrence": 0, "passed": 2, "total": 2},
        {"text": "f0", "occurrence": 0, "passed": 0, "total": 2},
        {"text": "expected_output", "occurrence": 0, "passed": 1, "total": 2},
    ]


def test_checks_sharing_a_text_pool_per_occurrence(iteration):
    """Two checks can earn the same text -- a needle searched in the transcript and
    again in the outputs -- and merging them would say one clause both held and did
    not, on a total above the arm's run count."""
    case_dir = iteration / "eval-1"
    for run_name in ("run-1", "run-2"):
        run_dir = case_dir / run_name
        run_dir.mkdir(parents=True)
        (run_dir / "grading.json").write_text(json.dumps({"assertion_results": [
            {"text": "Output includes: foo", "passed": True, "evidence": "e"},
            {"text": "Output includes: foo", "passed": False, "evidence": "e"},
        ]}), encoding="utf-8")
        (run_dir / "judge_grading.json").write_text(
            json.dumps({"assertion_results": []}), encoding="utf-8"
        )
    write_manifest(case_dir, "same-needle", {"run-1": "with_skill", "run-2": "without_skill"})

    block = benchmark.aggregate(iteration)["cases"]["same-needle"]["with_skill"]

    assert block["checks"] == [
        {"text": "Output includes: foo", "occurrence": 0, "passed": 1, "total": 1},
        {"text": "Output includes: foo", "occurrence": 1, "passed": 0, "total": 1},
    ]


def activate(case_dir, values):
    """Record ``skill_activated`` per run, as ``iterate`` does after the manifest."""
    for run_name, value in values.items():
        path = case_dir / run_name / "timing.json"
        timing = json.loads(path.read_text()) if path.exists() else {}
        timing["skill_activated"] = value
        path.write_text(json.dumps(timing), encoding="utf-8")


def two_runs_an_arm(iteration):
    case_dir = iteration / "eval-1"
    for run_name in ("run-1", "run-2", "run-3", "run-4"):
        write_run(case_dir, run_name, 1, 0, duration_ms=1000, tokens=100, judge=True)
    write_manifest(case_dir, "loading", {
        "run-1": "with_skill", "run-2": "without_skill",
        "run-3": "with_skill", "run-4": "without_skill",
    })
    return case_dir


def test_activation_is_counted_per_arm_per_case(iteration):
    case_dir = two_runs_an_arm(iteration)
    activate(case_dir, {"run-1": False, "run-2": False, "run-3": True, "run-4": False})

    result = benchmark.aggregate(iteration)

    assert result["activation"] == {"eval-1": {
        "with_skill": [False, True], "without_skill": [False, False],
    }}
    assert "loading" in result["cases"]
    assert result["cases_inconclusive"] == []


def test_a_case_whose_with_skill_runs_never_loaded_the_skill_is_excluded(iteration):
    """Its baseline was measured against itself, so its delta says nothing (#44)."""
    case_dir = two_runs_an_arm(iteration)
    activate(case_dir, {"run-1": False, "run-2": False, "run-3": False, "run-4": False})

    result = benchmark.aggregate(iteration)

    assert result["cases_inconclusive"] == ["eval-1"]
    assert result["cases_incomplete"] == ["eval-1"]
    assert result["cases"] == {}
    assert "delta" not in result["run_summary"]


def test_an_unknown_activation_never_excludes_a_case(iteration):
    case_dir = two_runs_an_arm(iteration)
    activate(case_dir, {"run-1": False, "run-2": False, "run-3": None, "run-4": False})

    result = benchmark.aggregate(iteration)

    assert result["cases_inconclusive"] == []
    assert "loading" in result["cases"]
