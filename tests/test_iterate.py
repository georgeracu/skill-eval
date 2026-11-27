"""A whole iteration, end to end, with no model in the loop."""

import json
import shutil
from dataclasses import replace

import pytest

import harness
from skill_eval import iterate, judge, workspace
from skill_eval.adapters import AdapterError, RunResult, RunSpec
from skill_eval.adapters.fake import Canned

MODEL = "test-model"


def make_workspace(tmp_path):
    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    space.mkdir()
    return skill, space


def run(tmp_path, adapter=None, **kwargs):
    skill, space = kwargs.pop("target", None) or make_workspace(tmp_path)
    return skill, space, iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=kwargs.pop("pack", harness.PACK),
        adapter=adapter or harness.Loop(),
        model=MODEL,
        seed=kwargs.pop("seed", "fixed"),
        **kwargs,
    )


def test_the_summary_json_lands_beside_the_results_file(tmp_path):
    skill, space, outcome = run(tmp_path)

    assert outcome.summary_path == skill / "evals" / "results" / "iteration-1.json"
    written = json.loads(outcome.summary_path.read_text(encoding="utf-8"))
    assert written["iteration"] == "iteration-1"
    assert written["pack_hash"] == outcome.benchmark["provenance"]["pack_hash"]
    assert written["baseline"] == outcome.benchmark["baseline"]
    assert written["run_summary"] == outcome.benchmark["run_summary"]
    assert "release-note" in written["cases"]


def test_three_cases_produce_every_artefact(tmp_path):
    """The phase 3 gate."""
    skill, space, outcome = run(tmp_path)

    assert outcome.iteration_dir == space / "iteration-1"
    for case in harness.CASES:
        case_dir = workspace.case_dir(outcome.iteration_dir, case["id"])
        assert workspace.manifest_path(case_dir).is_file()
        for run_dir in workspace.existing_run_dirs(case_dir):
            for artefact in ("transcript.md", "timing.json", "grading.json", "judge_grading.json"):
                assert (run_dir / artefact).is_file(), f"{run_dir.name} has no {artefact}"
            assert (run_dir / "outputs").is_dir()
    assert (outcome.iteration_dir / "benchmark.json").is_file()
    assert outcome.results_path == skill / "evals" / "results" / "iteration-1.md"
    assert outcome.results_path.is_file()


def test_the_skill_arm_scores_above_the_baseline(tmp_path):
    _, _, outcome = run(tmp_path)
    summary = outcome.benchmark["run_summary"]

    assert outcome.benchmark["baseline"] == "without_skill"
    assert summary["with_skill"]["pass_rate"]["mean"] == 1.0
    assert summary["without_skill"]["pass_rate"]["mean"] < 1.0
    assert summary["delta"]["pass_rate"] > 0
    assert outcome.benchmark["cases_incomplete"] == []


def test_the_judge_adds_a_verdict_the_script_could_not_reach(tmp_path):
    _, _, outcome = run(tmp_path)
    case = outcome.benchmark["cases"]["release-note"]

    assert case["with_skill"]["total"] == 4
    assert case["with_skill"]["passed"] == 4
    assert case["without_skill"]["passed"] == 2


def test_the_manifest_names_the_slug_the_pack_gave(tmp_path):
    _, _, outcome = run(tmp_path)
    manifest = json.loads(
        workspace.manifest_path(workspace.case_dir(outcome.iteration_dir, 1)).read_text()
    )

    assert manifest["slug"] == "release-note"
    assert sorted(v for k, v in manifest.items() if k != "slug") == [
        "with_skill", "without_skill"
    ]


def test_a_case_without_a_slug_is_named_after_its_id(tmp_path):
    pack = {"skill_name": "example-formatter", "evals": [
        dict(harness.CASES[0], slug=None),
    ]}
    pack["evals"][0].pop("slug")
    _, _, outcome = run(tmp_path, pack=pack)

    assert "case-1" in outcome.benchmark["cases"]


def test_a_second_call_resumes_rather_than_restarts(tmp_path):
    target = make_workspace(tmp_path)
    _, space, first = run(tmp_path, target=target)
    written = {
        path: path.read_text()
        for path in first.iteration_dir.rglob("transcript.md")
    }

    adapter = harness.Loop()
    _, _, second = run(tmp_path, adapter=adapter, target=target, iteration=1)

    assert second.skipped == ["release-note", "changelog", "readme"]
    assert adapter.calls == []
    assert {path: path.read_text() for path in second.iteration_dir.rglob("transcript.md")} \
        == written


def test_a_failed_run_degrades_its_case_and_spends_nothing_on_judging(tmp_path):
    replies = harness.canned()
    first = list(replies)[0]
    replies[first] = Canned(mode="timeout")
    adapter = harness.Loop(responses=replies)
    _, _, outcome = run(tmp_path, adapter=adapter)

    assert outcome.degraded == ["release-note"]
    assert len(adapter.judge_calls) == 2
    assert "eval-1" in outcome.benchmark["cases_incomplete"]
    assert "release-note" not in outcome.benchmark["cases"]
    assert outcome.benchmark["provenance"]["cases_degraded"] == ["release-note"]


def test_a_degraded_case_still_gets_a_manifest_so_the_iteration_can_be_read(tmp_path):
    replies = harness.canned()
    replies[list(replies)[0]] = Canned(mode="timeout")
    _, _, outcome = run(tmp_path, adapter=harness.Loop(responses=replies))

    assert workspace.manifest_path(workspace.case_dir(outcome.iteration_dir, 1)).is_file()


def test_a_judge_that_cannot_be_read_leaves_no_delta_from_mechanical_grading(tmp_path):
    """A delta from the mechanical assertions alone was published once while every
    judging call had failed, and nothing said so (#41)."""
    class Mumbling(harness.Loop):
        def judge(self, spec):
            from skill_eval.adapters import RunResult

            return RunResult(text="I would rather not say.", model=MODEL)

    _, _, outcome = run(tmp_path, adapter=Mumbling())

    assert len(outcome.judge_failures) == 3
    assert "did not return a verdict" in outcome.judge_failures[0]
    assert outcome.benchmark["cases"] == {}
    assert "delta" not in outcome.benchmark["run_summary"]
    assert outcome.benchmark["pairs_unjudged"] == 3
    assert outcome.benchmark["provenance"]["judge_failures"]
    assert "Delta" not in outcome.results_path.read_text(encoding="utf-8")


def test_the_snapshot_baseline_stages_the_snapshot_under_the_skill_name(tmp_path):
    skill, space = make_workspace(tmp_path)
    workspace.snapshot(skill, space)
    (workspace.snapshot_path(space) / "SKILL.md").write_text("# older\n", encoding="utf-8")
    adapter = harness.Loop()

    _, _, outcome = run(tmp_path, adapter=adapter, target=(skill, space), baseline="snapshot")

    assert outcome.benchmark["baseline"] == "old_skill"
    staged = {call["skill_dir"] for call in adapter.seen if call["skill_dir"]}
    assert {name.rsplit("/", 1)[-1] for name in staged} == {"example-formatter"}


def test_the_snapshot_baseline_refuses_to_invent_a_baseline(tmp_path):
    skill, space = make_workspace(tmp_path)

    with pytest.raises(iterate.IterateError, match="no snapshot exists"):
        run(tmp_path, target=(skill, space), baseline="snapshot")


def test_the_seed_reproduces_the_draws(tmp_path):
    def draws(seed):
        arms_rng, labels_rng = iterate.streams(seed)
        return [
            (workspace.assign_arms(["with_skill", "without_skill"], arms_rng),
             judge.order_labels(["run-1", "run-2"], labels_rng))
            for _ in range(5)
        ]

    assert draws("fixed") == draws("fixed")
    assert draws("fixed") != draws("other")


def test_an_unknown_baseline_is_refused_by_name(tmp_path):
    with pytest.raises(iterate.IterateError, match="unknown baseline"):
        run(tmp_path, baseline="the-old-one")


def test_a_degraded_case_is_retried_rather_than_stamped_permanent(tmp_path):
    """The manifest is written for a degraded case too, so keying the resume on it
    made one timed-out run a permanently smaller sample."""
    target = make_workspace(tmp_path)
    replies = harness.canned()
    replies[list(replies)[0]] = Canned(mode="timeout")
    _, _, first = run(tmp_path, adapter=harness.Loop(responses=replies), target=target)
    assert first.degraded == ["release-note"]

    _, _, second = run(tmp_path, adapter=harness.Loop(), target=target, iteration=1)

    assert second.skipped == ["changelog", "readme"]
    assert second.degraded == []
    assert "release-note" in second.benchmark["cases"]
    assert second.benchmark["provenance"]["cases_included"] == 3


def test_a_resumed_iteration_reports_the_cases_the_first_pass_degraded(tmp_path):
    """Read from the tree, not from this call's loop: a resume that only knows its
    own cases publishes cases_degraded none over an iteration that has one."""
    target = make_workspace(tmp_path)
    replies = harness.canned()
    replies[list(replies)[0]] = Canned(mode="timeout")
    run(tmp_path, adapter=harness.Loop(responses=replies), target=target)

    _, _, second = run(
        tmp_path, adapter=harness.Loop(responses=replies), target=target, iteration=1
    )

    assert second.benchmark["provenance"]["cases_degraded"] == ["release-note"]
    assert second.benchmark["provenance"]["cases_included"] == 2


def test_the_published_seed_reproduces_the_arms_across_a_resume(tmp_path):
    target = make_workspace(tmp_path)
    pack = {"skill_name": "example-formatter", "evals": harness.CASES[:2]}
    _, space, first = run(tmp_path, target=target, pack=pack, seed=None)
    published = first.benchmark["provenance"]["seed"]
    recorded = json.loads(
        workspace.manifest_path(workspace.case_dir(first.iteration_dir, 1)).read_text()
    )

    shutil.rmtree(workspace.case_dir(first.iteration_dir, 2))
    _, _, second = run(tmp_path, target=target, pack=pack, iteration=1, seed=None)

    assert second.benchmark["provenance"]["seed"] == published
    arms_rng, _ = iterate.streams(published)
    assert workspace.assign_arms(["with_skill", "without_skill"], arms_rng) == {
        run_name: config for run_name, config in recorded.items() if run_name != "slug"
    }


def test_input_hashes_are_recorded_in_provenance(tmp_path):
    _, _, outcome = run(tmp_path)
    prov = outcome.benchmark["provenance"]

    assert prov["pack_hash"]
    assert prov["bundle_hash"]
    assert "snapshot_hash" not in prov
    assert prov["input_drift_allowed"] == []


def test_a_resume_after_the_pack_changed_is_refused(tmp_path):
    target = make_workspace(tmp_path)
    skill, space = target
    run(tmp_path, target=target)
    pack_path = skill / "evals" / "evals.json"
    pack_path.write_text(pack_path.read_text(encoding="utf-8") + " ", encoding="utf-8")

    with pytest.raises(iterate.IterateError, match="pack"):
        run(tmp_path, target=target, iteration=1)


def test_a_resume_after_the_bundle_changed_is_refused(tmp_path):
    target = make_workspace(tmp_path)
    skill, space = target
    run(tmp_path, target=target)
    (skill / "SKILL.md").write_text("# example-formatter, changed\n", encoding="utf-8")

    with pytest.raises(iterate.IterateError, match="bundle"):
        run(tmp_path, target=target, iteration=1)


def test_a_resume_after_the_snapshot_changed_since_it_was_taken_is_refused(tmp_path):
    skill, space = make_workspace(tmp_path)
    workspace.snapshot(skill, space)
    run(tmp_path, target=(skill, space), baseline="snapshot")
    (workspace.snapshot_path(space) / "SKILL.md").write_text("# mutated\n", encoding="utf-8")

    with pytest.raises(iterate.IterateError, match="snapshot"):
        run(tmp_path, target=(skill, space), baseline="snapshot", iteration=1)


def test_a_resume_after_drift_is_permitted_with_the_override(tmp_path):
    target = make_workspace(tmp_path)
    skill, space = target
    run(tmp_path, target=target)
    (skill / "SKILL.md").write_text("# example-formatter, changed\n", encoding="utf-8")

    _, _, outcome = run(tmp_path, target=target, iteration=1, allow_input_drift=True)

    assert outcome.benchmark["provenance"]["input_drift_allowed"] == ["bundle"]


def test_the_override_fact_is_stable_across_a_further_resume(tmp_path):
    target = make_workspace(tmp_path)
    skill, space = target
    run(tmp_path, target=target)
    (skill / "SKILL.md").write_text("# example-formatter, changed\n", encoding="utf-8")
    run(tmp_path, target=target, iteration=1, allow_input_drift=True)

    _, _, outcome = run(tmp_path, target=target, iteration=1, allow_input_drift=True)

    assert outcome.benchmark["provenance"]["input_drift_allowed"] == ["bundle"]


def test_no_drift_is_reported_when_nothing_changed_between_calls(tmp_path):
    target = make_workspace(tmp_path)
    run(tmp_path, target=target)

    _, _, outcome = run(tmp_path, target=target, iteration=1)

    assert outcome.benchmark["provenance"]["input_drift_allowed"] == []


def test_resolve_state_mints_started_at_from_the_injected_clock(tmp_path):
    iteration_dir = tmp_path / "iteration-1"
    iteration_dir.mkdir()

    iterate.resolve_state(
        iteration_dir, "fixed", 1, {}, clock=lambda: "2026-06-01T00:00:00+00:00"
    )

    state = iterate.read_state(iteration_dir)
    assert state["started_at"] == "2026-06-01T00:00:00+00:00"


def test_a_second_seed_on_the_same_iteration_is_refused(tmp_path):
    target = make_workspace(tmp_path)
    run(tmp_path, target=target, seed="first")

    with pytest.raises(iterate.IterateError, match="already drew from seed"):
        run(tmp_path, target=target, iteration=1, seed="second")


def test_a_manifest_that_cannot_be_read_makes_the_case_run_again(tmp_path):
    target = make_workspace(tmp_path)
    _, _, first = run(tmp_path, target=target)
    workspace.manifest_path(workspace.case_dir(first.iteration_dir, 2)).write_text(
        "{ not json", encoding="utf-8"
    )

    _, _, second = run(tmp_path, target=target, iteration=1)

    assert second.skipped == ["release-note", "readme"]
    assert "changelog" in second.benchmark["cases"]
    assert second.benchmark["cases_incomplete"] == []


def test_every_run_leaves_a_runtime_log_whether_or_not_there_was_anything_to_say(tmp_path):
    """Writing it only when the runtime spoke made the file's presence the arm: only
    the skill arms can provoke a complaint about --plugin-dir."""

    class Noisy(harness.Loop):
        def run(self, spec):
            from dataclasses import replace

            result = super().run(spec)
            if spec.skill_root is not None:
                return replace(result, stderr="warning: plugin dir has no marketplace")
            return result

    _, _, outcome = run(tmp_path, adapter=Noisy())

    for case_dir in workspace.case_dirs(outcome.iteration_dir):
        present = {
            path.name: (path / "runtime.log").is_file()
            for path in workspace.existing_run_dirs(case_dir)
        }
        assert all(present.values()), present


def test_more_runs_per_arm_gives_every_arm_that_many_runs(tmp_path):
    """The whole point of asking for them: an arm's score rests on more than one
    draw, and the numbers say how many."""
    skill, space, outcome = run(tmp_path, runs=3)

    for case in harness.CASES:
        case_dir = workspace.case_dir(outcome.iteration_dir, case["id"])
        recorded = json.loads(workspace.manifest_path(case_dir).read_text())
        arms = [config for name, config in recorded.items() if workspace.is_run_name(name)]
        assert sorted(arms) == sorted(["with_skill", "without_skill"] * 3)
        assert len(workspace.existing_run_dirs(case_dir)) == 6

    for block in outcome.benchmark["cases"].values():
        for config in ("with_skill", "without_skill"):
            assert block[config]["runs"] == 3
    assert outcome.benchmark["provenance"]["runs_per_arm"] == 3


def test_each_repetition_is_judged_against_its_own_counterpart(tmp_path):
    """A judging call compares two attempts, so three runs an arm is three calls a
    case, each with its own record beside the runs it graded."""
    adapter = harness.Loop()
    skill, space, outcome = run(tmp_path, adapter=adapter, runs=3)

    assert len(adapter.judge_calls) == 3 * len(harness.CASES)
    for case in harness.CASES:
        case_dir = workspace.case_dir(outcome.iteration_dir, case["id"])
        records = sorted(path.name for path in case_dir.glob("judge-*.json"))
        assert records == ["judge-1.json", "judge-2.json", "judge-3.json"]


def test_a_case_pools_its_assertions_over_the_runs_of_each_arm(tmp_path):
    skill, space, outcome = run(tmp_path, runs=2)

    block = outcome.benchmark["cases"]["release-note"]["with_skill"]
    single = 4  # two mechanical assertions, the expected file, and the judge
    assert block["total"] == single * 2
    assert block["passed"] + block["failed"] == block["total"]


def test_the_run_count_has_to_be_at_least_one(tmp_path):
    with pytest.raises(iterate.IterateError):
        run(tmp_path, runs=0)


def test_the_arms_do_not_line_up_with_the_run_numbers_when_there_are_more_of_them(tmp_path):
    """With one run each the assignment can only be one of two orders. With three it
    could quietly become 'the first half is the treatment', which a run can read off
    its own directory name."""
    seen = set()
    for index in range(12):
        skill, space, outcome = run(tmp_path / f"seed-{index}", seed=f"s{index}", runs=3)
        case_dir = workspace.case_dir(outcome.iteration_dir, 1)
        recorded = json.loads(workspace.manifest_path(case_dir).read_text())
        seen.add(tuple(recorded[f"run-{n}"] for n in range(1, 7)))
    assert len(seen) > 2


def test_finishing_an_iteration_on_a_different_run_count_is_refused(tmp_path):
    """The seed alone no longer determines the draw. Resuming at another count re-ran
    the runs already on disk under an inverted assignment, failed on the manifest, and
    left the old one in place describing runs it no longer matched -- after which a
    resume at the original count skipped the case as finished and scored it against
    that stale manifest."""
    skill, space = make_workspace(tmp_path)
    run(tmp_path, target=(skill, space), runs=2)

    with pytest.raises(iterate.IterateError) as raised:
        run(tmp_path, target=(skill, space), runs=3, iteration=1)

    assert "--runs 3" in str(raised.value)


def test_finishing_an_iteration_on_the_count_it_started_with_is_fine(tmp_path):
    skill, space = make_workspace(tmp_path)
    run(tmp_path, target=(skill, space), runs=2)

    _, _, outcome = run(tmp_path, target=(skill, space), runs=2, iteration=1)

    assert sorted(outcome.skipped) == sorted(case["slug"] for case in harness.CASES)


def test_the_run_count_is_recorded_beside_the_seed(tmp_path):
    skill, space, outcome = run(tmp_path, runs=2)

    state = json.loads((outcome.iteration_dir / iterate.STATE).read_text())
    assert state["seed"] == "fixed"
    assert state["runs"] == 2


def test_started_at_is_minted_once_and_stable_across_a_resume(tmp_path):
    target = make_workspace(tmp_path)
    _, _, first = run(tmp_path, target=target, clock=lambda: "2026-01-01T00:00:00+00:00")

    assert first.benchmark["provenance"]["started_at"] == "2026-01-01T00:00:00+00:00"

    _, _, second = run(
        tmp_path, target=target, iteration=1, clock=lambda: "2026-02-02T00:00:00+00:00"
    )

    assert second.benchmark["provenance"]["started_at"] == "2026-01-01T00:00:00+00:00"


def test_started_at_never_reaches_the_rendered_markdown(tmp_path):
    _, _, outcome = run(tmp_path, clock=lambda: "2026-01-01T00:00:00+00:00")
    rendered = outcome.results_path.read_text(encoding="utf-8")

    assert "started_at" not in rendered
    assert "2026-01-01" not in rendered


def test_a_note_given_at_iterate_time_lands_in_the_results_file(tmp_path):
    _, _, outcome = run(tmp_path, note="checking the missing-preflight fix")

    assert outcome.benchmark["note"] == "checking the missing-preflight fix"
    assert "checking the missing-preflight fix" in outcome.results_path.read_text(
        encoding="utf-8"
    )


def test_no_note_key_when_none_was_given(tmp_path):
    _, _, outcome = run(tmp_path)

    assert "note" not in outcome.benchmark


def test_a_note_given_on_a_later_call_still_lands_after_a_resume(tmp_path):
    target = make_workspace(tmp_path)
    run(tmp_path, target=target)

    _, _, second = run(tmp_path, target=target, iteration=1, note="added after the fact")

    assert second.benchmark["note"] == "added after the fact"


def test_the_judge_can_run_on_a_different_runtime_from_the_runs(tmp_path):
    """Why this exists: a local model cheap enough to run every case is not necessarily
    good enough to grade one, and the judge is the instrument rather than the subject.
    Holding it fixed across two runtimes is the only thing that makes them comparable.
    """
    runner = harness.Loop()
    grader = harness.Loop()

    _, _, outcome = run(tmp_path, adapter=runner, judge_adapter=grader)

    assert grader.judge_calls, "no judging reached the judge adapter"
    assert not runner.judge_calls, "the runner adapter graded too, so the judge moved"
    assert runner.calls, "no case ran on the runner adapter"
    assert not grader.calls, "a case ran on the judge adapter"
    assert outcome.benchmark["provenance"]["judge_adapter"] == grader.name


def test_provenance_names_the_grading_runtime_even_when_it_is_the_running_one(tmp_path):
    """A reader comparing two results files should not have to infer from silence which
    of them held the judge somewhere else."""
    _, _, outcome = run(tmp_path)
    prov = outcome.benchmark["provenance"]

    assert prov["judge_adapter"] == prov["adapter"]


def test_the_judge_timeout_reaches_the_judge_call_and_not_the_run_call(tmp_path):
    """One shared timeout held a hung judge call for a run-sized budget; the two
    calls have to carry their own values for that to be fixable independently."""
    seen = {"run": [], "judge": []}

    class Watching(harness.Loop):
        def run(self, spec):
            bucket = "judge" if "## Attempt A" in spec.prompt else "run"
            seen[bucket].append(spec.timeout_seconds)
            return super().run(spec)

    run(tmp_path, adapter=Watching(), timeout_seconds=600.0, judge_timeout_seconds=45.0)

    assert seen["run"] and all(value == 600.0 for value in seen["run"])
    assert seen["judge"] and all(value == 45.0 for value in seen["judge"])


def test_parallel_execution_produces_identical_artefacts_to_sequential(tmp_path):
    """A thread pool over the existing blocking calls should not change what gets
    written -- only how many of a case's runs are in flight at once."""
    sequential_root = tmp_path / "sequential"
    parallel_root = tmp_path / "parallel"

    _, _, sequential = run(sequential_root, runs=3, parallel=1)
    _, _, parallel = run(parallel_root, runs=3, parallel=4)

    def without_run_specific_provenance(benchmark):
        excluded = {"parallel", "started_at"}
        provenance = {k: v for k, v in benchmark["provenance"].items() if k not in excluded}
        return {**benchmark, "provenance": provenance}

    assert without_run_specific_provenance(sequential.benchmark) \
        == without_run_specific_provenance(parallel.benchmark)
    assert sequential.benchmark["provenance"]["parallel"] == 1
    assert parallel.benchmark["provenance"]["parallel"] == 4


def test_parallel_execution_does_not_disturb_the_rng_draws(tmp_path):
    """Every run's arm is drawn up front in ``run_iteration``, before any run
    executes, so running them out of order over a thread pool must not touch which
    configuration any run holds."""
    sequential_root = tmp_path / "sequential"
    parallel_root = tmp_path / "parallel"

    _, _, sequential = run(sequential_root, runs=4, parallel=1)
    _, _, parallel = run(parallel_root, runs=4, parallel=3)

    for case in harness.CASES:
        seq_manifest = json.loads(
            workspace.manifest_path(
                workspace.case_dir(sequential.iteration_dir, case["id"])
            ).read_text()
        )
        par_manifest = json.loads(
            workspace.manifest_path(
                workspace.case_dir(parallel.iteration_dir, case["id"])
            ).read_text()
        )
        assert seq_manifest == par_manifest


def test_parallel_bounds_how_many_run_calls_are_in_flight_at_once(tmp_path):
    """Opt-in and bounded: --parallel N caps concurrency at N rather than firing every
    pending run of a case at once."""
    import threading
    import time

    lock = threading.Lock()
    state = {"current": 0, "peak": 0}

    class Slow(harness.Loop):
        def run(self, spec):
            if "## Attempt A" in spec.prompt:
                return super().run(spec)
            with lock:
                state["current"] += 1
                state["peak"] = max(state["peak"], state["current"])
            time.sleep(0.05)
            try:
                return super().run(spec)
            finally:
                with lock:
                    state["current"] -= 1

    pack = {"skill_name": harness.SKILL_NAME, "evals": harness.CASES[:1]}
    run(tmp_path, adapter=Slow(), pack=pack, runs=4, parallel=2)

    assert state["peak"] <= 2
    assert state["peak"] > 1, "the pool never actually overlapped two runs"


def test_parallel_below_one_is_refused(tmp_path):
    with pytest.raises(iterate.IterateError, match="--parallel"):
        run(tmp_path, parallel=0)


def test_no_prior_iteration_refuses_to_invent_a_spend_estimate(tmp_path):
    lines = []
    run(tmp_path, progress=lines.append)

    assert any("no earlier iteration is committed" in line for line in lines)
    assert not any("spend estimate:" in line and "~=" in line for line in lines)


def test_a_prior_iterations_token_mean_seeds_the_next_estimate(tmp_path):
    target = make_workspace(tmp_path)
    run(tmp_path, target=target)

    lines = []
    run(tmp_path, target=target, progress=lines.append)

    assert any("spend estimate:" in line and "~=" in line for line in lines)


def test_the_spend_estimate_never_sources_the_iteration_about_to_run(tmp_path):
    """A resume of iteration N must not read iteration N's own partial summary as
    though it were the prior iteration."""
    target = make_workspace(tmp_path)
    run(tmp_path, target=target)  # iteration-1, committed
    run(tmp_path, target=target, iteration=2)  # a fresh iteration-2, committed

    lines = []
    run(tmp_path, target=target, iteration=2, progress=lines.append)

    assert any("iteration-1" in line for line in lines if "spend estimate:" in line)


def test_a_failed_preflight_probe_refuses_to_start_and_spends_nothing(tmp_path):
    from skill_eval.adapters import Check, Health

    class Unhealthy(harness.Loop):
        def check(self, model=None):
            return Health(self.name, [Check("structured output", False, "probe failed")])

    adapter = Unhealthy()
    with pytest.raises(iterate.IterateError, match="preflight-probe failed"):
        run(tmp_path, adapter=adapter, preflight_probe=True)

    assert adapter.calls == []
    assert adapter.judge_calls == []


def test_a_healthy_preflight_probe_does_not_block_the_iteration(tmp_path):
    _, _, outcome = run(tmp_path, preflight_probe=True)

    assert outcome.benchmark["cases_incomplete"] == []


def test_progress_reports_each_run_and_judgement_without_naming_the_arm(tmp_path):
    lines = []

    _, _, outcome = run(tmp_path, progress=lines.append)

    assert any("run-1" in line for line in lines)
    assert any("run-2" in line for line in lines)
    assert any("judged pair" in line for line in lines)
    assert any("release-note" in line for line in lines)
    for line in lines:
        assert "with_skill" not in line
        assert "without_skill" not in line
        assert "old_skill" not in line


def test_progress_names_an_already_complete_case_as_skipped(tmp_path):
    target = make_workspace(tmp_path)
    run(tmp_path, target=target)

    lines = []
    run(tmp_path, target=target, iteration=1, progress=lines.append)

    assert any("already complete, skipping" in line for line in lines)


class _FailOnCall(harness.Loop):
    """Every ordinary run call succeeds except the ``fail_at``-th one, which comes
    back as a run that never happened. Judge calls are untouched and uncounted,
    since the point of this double is to isolate resume behaviour for a specific
    run without also perturbing which pairs get judged on the first pass."""

    def __init__(self, fail_at, **kwargs):
        super().__init__(**kwargs)
        self.fail_at = fail_at
        self.run_call_count = 0

    def run(self, spec):
        if "## Attempt A" in spec.prompt:
            return super().run(spec)
        self.run_call_count += 1
        if self.run_call_count == self.fail_at:
            return RunResult(failure="synthetic timeout", model=spec.model)
        return super().run(spec)


def test_a_resume_reuses_graded_runs_and_only_reruns_the_one_that_failed(tmp_path):
    """--runs 3 pays for six run calls a case; one late failure used to re-pay every
    run that had already finished."""
    target = make_workspace(tmp_path)
    pack = {"skill_name": harness.SKILL_NAME, "evals": harness.CASES[:1]}

    first_adapter = _FailOnCall(fail_at=6)
    _, _, first = run(tmp_path, target=target, pack=pack, runs=3, adapter=first_adapter)
    assert first.degraded == ["release-note"]

    second_adapter = harness.Loop()
    _, _, second = run(
        tmp_path, target=target, pack=pack, runs=3, iteration=1, adapter=second_adapter
    )

    assert len(second_adapter.calls) == 1, "only the failed run should have been re-executed"
    assert second.degraded == []
    assert "release-note" in second.benchmark["cases"]
    assert second.benchmark["cases"]["release-note"]["with_skill"]["runs"] == 3


def test_a_resume_rejudges_a_failed_pair_without_rerunning_its_runs(tmp_path):
    """A case whose runs all succeeded but whose judging failed used to read as
    complete and sit there forever, with hand-deleting the case directory as the
    only documented way out."""
    target = make_workspace(tmp_path)
    pack = {"skill_name": harness.SKILL_NAME, "evals": harness.CASES[:1]}

    class Mumbling(harness.Loop):
        def judge(self, spec):
            return RunResult(text="I would rather not say.", model=MODEL)

    first_adapter = Mumbling()
    _, _, first = run(tmp_path, target=target, pack=pack, adapter=first_adapter)
    assert first.judge_failures
    assert not iterate.complete(workspace.case_dir(first.iteration_dir, 1))

    second_adapter = harness.Loop()
    _, _, second = run(tmp_path, target=target, pack=pack, iteration=1, adapter=second_adapter)

    assert second_adapter.calls == [], "no run should have been re-executed"
    assert second_adapter.judge_calls, "the failed pair should have been rejudged"
    assert second.judge_failures == []
    assert "release-note" in second.benchmark["cases"]
    assert second.benchmark["cases_incomplete"] == []


def test_an_already_judged_pair_is_not_rejudged_on_resume(tmp_path):
    """Rejudging a pair that already carries a verdict would spend tokens twice for
    nothing: the manifest gate on ``complete`` used to be the only thing standing
    between a corrupted or missing manifest and exactly that."""
    target = make_workspace(tmp_path)
    _, _, first = run(tmp_path, target=target)
    workspace.manifest_path(workspace.case_dir(first.iteration_dir, 1)).unlink()

    second_adapter = harness.Loop()
    _, _, second = run(tmp_path, target=target, iteration=1, adapter=second_adapter)

    assert second_adapter.calls == []
    assert second_adapter.judge_calls == []
    assert "release-note" in second.benchmark["cases"]


def test_an_adapter_error_escapes_run_iteration_rather_than_being_recorded(tmp_path):
    """A missing binary fails every remaining case identically, so the harness lets
    ``AdapterError`` escape rather than grinding through the whole pack recording the
    same unreachable-runtime failure case by case."""
    from skill_eval.adapters import AdapterError

    class Unreachable(harness.Loop):
        def run(self, spec):
            raise AdapterError("claude is not on PATH; run skill-eval doctor")

    skill, space = make_workspace(tmp_path)
    with pytest.raises(AdapterError, match="not on PATH"):
        iterate.run_iteration(
            skill=skill,
            workspace_dir=space,
            pack=harness.PACK,
            adapter=Unreachable(),
            model=MODEL,
            seed="fixed",
        )

    iteration_dir = workspace.iteration_dir(space, 1)
    assert not workspace.case_dir(iteration_dir, 2).exists()
    assert not workspace.case_dir(iteration_dir, 3).exists()


def test_a_resume_after_a_judge_side_adapter_error_rejudges_only_what_is_missing(tmp_path):
    """A judge-side AdapterError aborts the iteration the same way a run-side one does
    (#15) -- the runs already paid for stay on disk, and a resume rejudges only the
    pair that never got a verdict, the same recovery #12 gave a run-side abort."""
    from skill_eval.adapters import AdapterError

    target = make_workspace(tmp_path)
    pack = {"skill_name": harness.SKILL_NAME, "evals": harness.CASES[:2]}

    class UnreachableJudge(harness.Loop):
        def __init__(self, fail_at, **kwargs):
            super().__init__(**kwargs)
            self.fail_at = fail_at
            self.judge_call_count = 0

        def judge(self, spec):
            self.judge_call_count += 1
            if self.judge_call_count == self.fail_at:
                raise AdapterError("judge is not on PATH; run skill-eval doctor")
            return super().judge(spec)

    first_adapter = UnreachableJudge(fail_at=2)
    with pytest.raises(AdapterError, match="not on PATH"):
        run(tmp_path, target=target, pack=pack, adapter=first_adapter)

    iteration_dir = workspace.iteration_dir(target[1], 1)
    assert iterate.complete(workspace.case_dir(iteration_dir, 1))
    assert not iterate.complete(workspace.case_dir(iteration_dir, 2))

    second_adapter = harness.Loop()
    _, _, second = run(tmp_path, target=target, pack=pack, iteration=1, adapter=second_adapter)

    assert second.judge_failures == []
    assert second_adapter.calls == [], "no run should have been re-executed"
    assert len(second_adapter.judge_calls) == 1, "only the missing pair should have been rejudged"
    assert set(second.benchmark["cases"]) == {"release-note", "changelog"}
    assert second.benchmark["cases_incomplete"] == []


def test_an_adapter_error_under_parallel_execution_cancels_runs_not_yet_started(tmp_path):
    """The sequential escape test above covers --parallel 1, where nothing is ever
    in flight but the one run that failed. Under --parallel N the failing run's
    siblings are dispatched to worker threads before the exception is known, so the
    guarantee that matters here is narrower: whatever has not yet started must not
    start once the runtime is known unreachable. Made robust to scheduling by
    asserting fewer than every pending run executed, rather than an exact count."""
    import threading
    import time

    from skill_eval.adapters import AdapterError

    lock = threading.Lock()
    state = {"calls": 0}

    class DiesOnFirstCall(harness.Loop):
        def run(self, spec):
            if "## Attempt A" in spec.prompt:
                return super().run(spec)
            with lock:
                state["calls"] += 1
                mine = state["calls"]
            if mine == 1:
                raise AdapterError("claude is not on PATH; run skill-eval doctor")
            time.sleep(0.05)
            return super().run(spec)

    pack = {"skill_name": harness.SKILL_NAME, "evals": harness.CASES[:1]}
    skill, space = make_workspace(tmp_path)

    with pytest.raises(AdapterError, match="not on PATH"):
        iterate.run_iteration(
            skill=skill,
            workspace_dir=space,
            pack=pack,
            adapter=DiesOnFirstCall(),
            model=MODEL,
            seed="fixed",
            runs=4,
            parallel=4,
        )

    total_pending = 2 * 4  # two arms, four runs each
    assert state["calls"] < total_pending, (
        "a run queued behind the failure still executed after the runtime was known "
        "unreachable"
    )



class SettingsLoop(harness.Loop):
    supports_settings = True


def settings_target(tmp_path):
    pack = {**harness.PACK, "runner_settings": "runner-settings.json"}
    skill = harness.make_skill(tmp_path, pack=pack)
    (skill / "evals" / "runner-settings.json").write_text(
        '{"permissions": {"allow": ["Bash(python3 -m unittest *)"]}}', encoding="utf-8"
    )
    space = workspace.workspace_for(skill)
    space.mkdir()
    return skill, space, pack


def test_runner_settings_reach_every_run_and_never_the_judge(tmp_path):
    skill, space, pack = settings_target(tmp_path)
    adapter = SettingsLoop()
    run(tmp_path, adapter=adapter, target=(skill, space), pack=pack)

    expected = (skill / "evals" / "runner-settings.json").resolve()
    runs = [spec for spec in adapter.calls if spec not in adapter.judge_calls]
    assert runs and all(spec.settings == expected for spec in runs)
    assert adapter.judge_calls and all(spec.settings is None for spec in adapter.judge_calls)


def test_runner_settings_on_an_adapter_without_support_are_refused_before_any_run(tmp_path):
    skill, space, pack = settings_target(tmp_path)
    adapter = harness.Loop()
    with pytest.raises(iterate.IterateError, match="cannot honour it"):
        run(tmp_path, adapter=adapter, target=(skill, space), pack=pack)
    assert adapter.seen == []
    assert not (space / "iteration-1").exists()


def test_the_fake_refuses_runner_settings_it_would_otherwise_ignore(tmp_path):
    spec = RunSpec(prompt="p", cwd=tmp_path, model=MODEL, settings=tmp_path / "s.json")
    with pytest.raises(AdapterError, match="fake cannot honour runner_settings"):
        harness.Loop().run(spec)


def test_a_resume_after_the_runner_settings_changed_is_refused(tmp_path):
    skill, space, pack = settings_target(tmp_path)
    iteration = space / "iteration-1"
    iteration.mkdir()
    iterate.resolve_state(
        iteration,
        "fixed",
        1,
        iterate.compute_input_hashes(
            skill, workspace.snapshot_path(space), None, skill / "evals" / "runner-settings.json"
        ),
    )
    (skill / "evals" / "runner-settings.json").write_text("{}", encoding="utf-8")
    with pytest.raises(iterate.IterateError, match="runner_settings"):
        run(tmp_path, adapter=SettingsLoop(), target=(skill, space), pack=pack, iteration=1)


class _JudgeDown(harness.Loop):
    def judge(self, spec):
        return RunResult(failure="exit 1", exit_code=1, model=MODEL)


def test_three_pairs_failing_the_same_transient_way_abort_the_iteration(tmp_path):
    """The counter spans cases: at one run an arm a case has one pair, and a count kept
    per case would never reach the limit (#42)."""
    adapter = _JudgeDown()

    with pytest.raises(iterate.JudgeOutage, match="3 pairs in a row with 'exit 1'"):
        run(tmp_path, adapter=adapter)

    assert len(adapter.judge_calls) == 3 * (judge.RETRIES + 1)
    assert not (tmp_path / harness.SKILL_NAME / "evals" / "results").exists()


def test_a_judged_pair_between_failures_resets_the_count(tmp_path):
    """Six pairs judged fail, fail, ok, fail, fail, ok: a failing pair spends three
    calls and a judged one spends one, so calls 1-6 and 8-13 fail."""
    class Intermittent(harness.Loop):
        def judge(self, spec):
            if len(self.judge_calls) in {*range(1, 7), *range(8, 14)}:
                return RunResult(failure="exit 1", exit_code=1, model=MODEL)
            return super().judge(spec)

    _, _, outcome = run(tmp_path, adapter=Intermittent(), runs=2)

    assert len(outcome.judge_failures) == 4


def test_failures_with_different_reasons_do_not_abort(tmp_path):
    class Varied(harness.Loop):
        def judge(self, spec):
            reason = "exit 1" if (len(self.judge_calls) - 1) // 3 % 2 == 0 else "exit 2"
            return RunResult(failure=reason, exit_code=1, model=MODEL)

    _, _, outcome = run(tmp_path, adapter=Varied())

    assert len(outcome.judge_failures) == 3


def activating(value):
    return harness.Loop({
        prompt: replace(reply, activates=value) for prompt, reply in harness.canned().items()
    })


def test_every_run_records_whether_it_loaded_the_skill(tmp_path):
    _, _, outcome = run(tmp_path, adapter=activating(True))

    activation = outcome.benchmark["activation"]
    assert len(activation) == len(harness.CASES)
    assert all(
        case == {"with_skill": [True], "without_skill": [False]} for case in activation.values()
    )
    for timing in outcome.iteration_dir.rglob(workspace.TIMING):
        assert isinstance(json.loads(timing.read_text())["skill_activated"], bool)


def test_every_run_records_its_tool_calls_after_the_manifest(tmp_path):
    """The blindness test proves the field is absent before the manifest; this proves it
    arrives after, and that only a treated run read the staged SKILL.md (#69)."""
    _, _, outcome = run(tmp_path)

    for case_dir in workspace.case_dirs(outcome.iteration_dir):
        arms = json.loads(workspace.manifest_path(case_dir).read_text())
        for name, config in arms.items():
            if not workspace.is_run_name(name):
                continue
            calls = json.loads((case_dir / name / workspace.TIMING).read_text())["tool_calls"]
            read_skill = [call for call in calls if call["path"].endswith("SKILL.md")]
            assert bool(read_skill) == (config == "with_skill")


def test_cases_whose_skill_never_loaded_publish_no_delta(tmp_path):
    _, _, outcome = run(tmp_path, adapter=activating(False))

    assert len(outcome.benchmark["cases_inconclusive"]) == len(harness.CASES)
    assert outcome.benchmark["cases"] == {}
    assert "delta" not in outcome.benchmark["run_summary"]
    text = outcome.results_path.read_text(encoding="utf-8")
    assert "## Skill activation" in text
    assert "no with-skill run loaded the skill" in text


def test_a_runtime_with_no_session_record_reads_unknown_and_excludes_nothing(tmp_path):
    _, _, outcome = run(tmp_path)

    assert outcome.benchmark["cases_inconclusive"] == []
    assert all(
        values == [None]
        for case in outcome.benchmark["activation"].values()
        for values in case.values()
    )
