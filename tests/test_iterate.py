"""A whole iteration, end to end, with no model in the loop."""

import json

import pytest

import harness
from skill_eval import iterate, judge, workspace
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


def test_a_judge_that_cannot_be_read_leaves_the_mechanical_grading_standing(tmp_path):
    class Mumbling(harness.Loop):
        def judge(self, spec):
            from skill_eval.adapters import RunResult

            return RunResult(text="I would rather not say.", model=MODEL)

    _, _, outcome = run(tmp_path, adapter=Mumbling())

    assert len(outcome.judge_failures) == 3
    assert "did not return a JSON object" in outcome.judge_failures[0]
    assert outcome.benchmark["cases"]["release-note"]["with_skill"]["total"] == 3
    assert outcome.benchmark["run_summary"]["delta"]["pass_rate"] > 0
    assert outcome.benchmark["provenance"]["judge_failures"]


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
