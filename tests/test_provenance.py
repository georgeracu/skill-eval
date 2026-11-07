"""What the number is worth, recorded beside the number."""

import json

import harness
from skill_eval import __version__, iterate, provenance, report, workspace


def make_iteration(tmp_path, adapter=None):
    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    space.mkdir()
    return iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=harness.PACK,
        adapter=adapter or harness.Loop(),
        model="test-model",
        judge_model="judge-model",
        seed="fixed",
    )


def test_the_block_records_the_run_rather_than_the_flag(tmp_path):
    outcome = make_iteration(tmp_path)
    block = outcome.benchmark["provenance"]

    assert block["harness_version"] == __version__
    assert block["adapter"] == "fake"
    assert block["runtime_version"] == "fake"
    assert block["runner_model"] == ["test-model"]
    assert block["judge_model"] == ["judge-model"]
    assert block["judge_model_requested"] == "judge-model"
    assert block["runner_model_requested"] == "test-model"
    assert block["sandbox"] == "tmpdir, no runtime"
    assert block["network_isolated"] is False
    assert block["seed"] == "fixed"
    assert block["cases_total"] == 3
    assert block["cases_included"] == 3
    assert block["cases_degraded"] == []


def test_both_timeouts_are_recorded_at_their_defaults(tmp_path):
    """A degraded-by-timeout case is only interpretable later if the budget it
    ran under is on the record -- one shared timeout does not say which one."""
    from skill_eval.adapters import DEFAULT_JUDGE_TIMEOUT, DEFAULT_TIMEOUT

    outcome = make_iteration(tmp_path)
    block = outcome.benchmark["provenance"]

    assert block["timeout_seconds"] == DEFAULT_TIMEOUT
    assert block["judge_timeout_seconds"] == DEFAULT_JUDGE_TIMEOUT


def test_a_non_default_judge_timeout_is_recorded_distinctly_from_the_run_timeout(tmp_path):
    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    space.mkdir()

    outcome = iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=harness.PACK,
        adapter=harness.Loop(),
        model="test-model",
        seed="fixed",
        timeout_seconds=600.0,
        judge_timeout_seconds=45.0,
    )
    block = outcome.benchmark["provenance"]

    assert block["timeout_seconds"] == 600.0
    assert block["judge_timeout_seconds"] == 45.0


def test_the_models_are_read_back_from_the_runs(tmp_path):
    outcome = make_iteration(tmp_path)
    resolved, canonical = provenance.observed_models(outcome.iteration_dir)

    assert resolved == ["test-model"]
    assert canonical == ["test-model"]


def test_a_run_that_billed_a_different_model_than_it_was_asked_for_is_named(tmp_path):
    """The flag says one thing and the runtime resolves another; two iterations on
    different context windows otherwise carry identical provenance."""

    class Rebinding(harness.Loop):
        def run(self, spec):
            from dataclasses import replace

            result = super().run(spec)
            return replace(result, model="something-else[1m]", model_canonical="something-else")

    outcome = make_iteration(tmp_path, adapter=Rebinding())

    assert outcome.benchmark["provenance"]["runner_model"] == ["something-else[1m]"]
    assert outcome.benchmark["provenance"]["runner_model_canonical"] == ["something-else"]


def test_an_adapter_that_cannot_report_its_version_says_unknown(tmp_path):
    class Mute(harness.Loop):
        def version(self):
            raise OSError("no binary")

    outcome = make_iteration(tmp_path, adapter=Mute())

    assert outcome.benchmark["provenance"]["runtime_version"] == "unknown"


def test_judge_tokens_are_summed_across_every_judging_call(tmp_path):
    """The fake judge bills 500 input and 60 output tokens a call, one call a case
    at --runs 1, three cases in the pack."""
    outcome = make_iteration(tmp_path)

    assert outcome.benchmark["provenance"]["judge_tokens"] == 560 * 3


def test_judge_tokens_are_read_back_from_disk(tmp_path):
    outcome = make_iteration(tmp_path)

    assert provenance.observed_judge_tokens(outcome.iteration_dir) == 560 * 3


def test_judge_tokens_are_tallied_from_hand_written_records(tmp_path):
    iteration = tmp_path / "iteration-1"
    case = iteration / "eval-1"
    case.mkdir(parents=True)
    (case / "judge-1.json").write_text(json.dumps({
        "calls": [{"total_tokens": 100, "failure": "no verdict"}, {"total_tokens": 250}],
        "failure": None,
    }), encoding="utf-8")
    (case / "judge-2.json").write_text(json.dumps({
        "calls": [{"total_tokens": 75}], "failure": None,
    }), encoding="utf-8")

    assert provenance.observed_judge_tokens(iteration) == 425


def test_label_pass_rates_are_tallied_from_the_judge_gradings(tmp_path):
    iteration = tmp_path / "iteration-1"
    case = iteration / "eval-1"
    for name, label, passed in (("run-1", "A", True), ("run-2", "B", False), ("run-3", "A", False)):
        run_dir = case / name
        run_dir.mkdir(parents=True)
        (run_dir / "judge_grading.json").write_text(json.dumps({
            "assertion_results": [{"text": "x", "passed": passed}],
            "judged_by": {"model": "m", "label": label},
        }), encoding="utf-8")

    assert provenance.observed_label_pass_rates(iteration) == {
        "A": {"passed": 1, "total": 2, "pass_rate": 0.5},
        "B": {"passed": 0, "total": 1, "pass_rate": 0.0},
    }


def test_label_pass_rates_ignore_a_run_with_no_readable_verdict(tmp_path):
    iteration = tmp_path / "iteration-1"
    run_dir = iteration / "eval-1" / "run-1"
    run_dir.mkdir(parents=True)
    (run_dir / "judge_grading.json").write_text("{ not json", encoding="utf-8")

    assert provenance.observed_label_pass_rates(iteration) == {}


def test_label_pass_rates_land_in_provenance_after_every_verdict_is_written(tmp_path):
    """Blindness is not weakened by this: it aggregates over labels only, and only
    once every judge_grading.json in the iteration already exists."""
    outcome = make_iteration(tmp_path)
    tally = outcome.benchmark["provenance"]["label_pass_rates"]

    assert set(tally) <= {"A", "B"}
    assert sum(v["total"] for v in tally.values()) == 6


def test_the_block_is_printed_above_the_numbers(tmp_path):
    outcome = make_iteration(tmp_path)
    rendered = outcome.results_path.read_text(encoding="utf-8")

    assert rendered.index("## Provenance") < rendered.index("## Summary")
    assert "| network_isolated | false |" in rendered
    assert "| judge_model | judge-model |" in rendered
    assert rendered.index("| judge_model |") < rendered.index("| seed |")


def test_a_judge_that_never_ran_is_not_recorded_as_having_judged(tmp_path):
    """The requested model stands on its own; nothing pretends it produced a verdict."""

    class Mumbling(harness.Loop):
        def judge(self, spec):
            from skill_eval.adapters import RunResult

            return RunResult(text="no", model="judge-model")

    outcome = make_iteration(tmp_path, adapter=Mumbling())
    block = outcome.benchmark["provenance"]

    assert block["judge_model"] == []
    assert block["judge_model_requested"] == "judge-model"


def test_the_benchmark_on_disk_carries_the_block(tmp_path):
    outcome = make_iteration(tmp_path)
    written = json.loads((outcome.iteration_dir / "benchmark.json").read_text())

    assert written["provenance"]["adapter"] == "fake"


def test_provenance_survives_an_iteration_where_every_run_failed(tmp_path):
    from skill_eval.adapters.fake import Canned

    replies = {prompt: Canned(mode="timeout") for prompt in harness.canned()}
    outcome = make_iteration(tmp_path, adapter=harness.Loop(responses=replies))
    block = outcome.benchmark["provenance"]

    assert block["cases_included"] == 0
    assert len(block["cases_degraded"]) == 3
    assert block["runner_model"] == ["test-model"]
    assert report.render(outcome.benchmark, "iteration-1")


def test_runner_settings_are_recorded_by_path_and_hash(tmp_path):
    pack = {**harness.PACK, "runner_settings": "runner-settings.json"}
    skill = harness.make_skill(tmp_path, pack=pack)
    settings = skill / "evals" / "runner-settings.json"
    settings.write_text('{"permissions": {"allow": ["Bash(git *)"]}}', encoding="utf-8")
    space = workspace.workspace_for(skill)
    space.mkdir()

    class SettingsLoop(harness.Loop):
        supports_settings = True

    outcome = iterate.run_iteration(
        skill=skill, workspace_dir=space, pack=pack, adapter=SettingsLoop(),
        model="test-model", seed="fixed",
    )
    block = outcome.benchmark["provenance"]
    assert block["sandbox"] == "tmpdir, no runtime + runner settings"
    assert block["runner_settings"] == "runner-settings.json"
    assert block["runner_settings_hash"] == workspace.hash_file(settings)
    rendered = outcome.results_path.read_text(encoding="utf-8")
    assert "| runner_settings | runner-settings.json |" in rendered


def test_a_pack_without_runner_settings_records_none(tmp_path):
    block = make_iteration(tmp_path).benchmark["provenance"]
    assert "runner_settings" not in block
    assert "runner_settings_hash" not in block
