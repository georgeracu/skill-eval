"""One case, both arms, no model in the loop."""

import json
import shutil
from dataclasses import replace
from random import Random

import pytest

from skill_eval import benchmark, grade, report, runner, workspace
from skill_eval.adapters.fake import Canned, FakeAdapter

PROMPT = "Format the release note in outputs/note.md."

CASE = {
    "id": 1,
    "prompt": PROMPT,
    "expected_output": "A two-space indented note.",
    "assertions": {"must_include": ["two spaces"], "must_not_include": ["tabs"]},
    "expected_files": ["note.md"],
}

SKILL_BODY = "# formatter\nIndent every line with two spaces.\n"

SENT = runner.compose_prompt(CASE)
"""What the adapter is actually handed: the case prompt plus the output convention."""


def make_bundle(tmp_path, name="example-formatter", body=SKILL_BODY):
    bundle = tmp_path / name
    bundle.mkdir()
    (bundle / "SKILL.md").write_text(body, encoding="utf-8")
    return bundle


def make_adapter():
    return FakeAdapter({
        SENT: Canned(
            text="Wrote the note.\n{skill}",
            duration_ms=4000,
            files={"note.md": "  the note, as asked\n"},
        )
    })


def test_a_run_leaves_the_three_artefacts_behind(tmp_path):
    record = runner.execute(make_adapter(), CASE, tmp_path / "run-1", model="test-model")

    assert record.ok
    assert (record.run_dir / "transcript.md").read_text().startswith("Wrote the note.")
    assert (record.run_dir / "outputs" / "note.md").is_file()
    assert json.loads((record.run_dir / "timing.json").read_text())["duration_ms"] == 4000


def test_the_arm_that_carries_the_skill_says_so_only_in_its_answer(tmp_path):
    adapter = make_adapter()
    bundle = make_bundle(tmp_path)

    with_skill = runner.execute(
        adapter,
        CASE,
        tmp_path / "eval-1" / "run-1",
        model="test-model",
        skill_bundle=bundle,
        skill_name=bundle.name,
    )
    without = runner.execute(adapter, CASE, tmp_path / "eval-1" / "run-2", model="test-model")

    assert "two spaces" in (with_skill.run_dir / "transcript.md").read_text()
    assert "two spaces" not in (without.run_dir / "transcript.md").read_text()
    for run_dir in (with_skill.run_dir, without.run_dir):
        for path in run_dir.rglob("*"):
            assert "skill" not in path.name or path.name == "skill-eval"
        assert "with_skill" not in (run_dir / "timing.json").read_text()


def test_the_prompt_is_the_same_in_both_arms(tmp_path):
    adapter = make_adapter()
    bundle = make_bundle(tmp_path)
    runner.execute(
        adapter, CASE, tmp_path / "run-1", model="m", skill_bundle=bundle, skill_name=bundle.name
    )
    runner.execute(adapter, CASE, tmp_path / "run-2", model="m")

    sent = {call.prompt for call in adapter.calls}
    assert sent == {SENT}
    assert PROMPT in SENT and "outputs/" in SENT
    for label in ("with_skill", "without_skill", "old_skill", "run-1"):
        assert label not in SENT


def test_the_sandbox_does_not_outlive_the_run(tmp_path):
    adapter = make_adapter()
    runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")
    assert not adapter.calls[0].cwd.exists()


def test_a_failed_run_is_recorded_rather_than_raised(tmp_path):
    adapter = FakeAdapter({SENT: Canned(text="half an answer", mode="fail")})

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert not record.ok
    assert record.failure == "exit 1"
    assert json.loads((record.run_dir / "timing.json").read_text())["failure"] == "exit 1"


def test_a_timeout_still_leaves_a_timing_file(tmp_path):
    adapter = FakeAdapter({SENT: Canned(mode="timeout")})

    record = runner.execute(
        adapter, CASE, tmp_path / "run-1", model="test-model", timeout_seconds=30
    )

    assert "timed out" in record.failure
    assert (record.run_dir / "transcript.md").read_text() == ""
    assert (record.run_dir / "timing.json").is_file()


def test_a_denied_run_with_nothing_to_show_is_degraded(tmp_path):
    """No answer and nothing written is the one shape a denial settles."""
    adapter = FakeAdapter({SENT: Canned(text="   \n", mode="denied")})

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert not record.ok
    assert "permission denied" in record.failure


def test_a_denied_run_that_only_asked_for_permission_is_still_graded(tmp_path):
    """The limit of the rule, pinned so it stays a decision rather than an accident.

    Prose asking for permission is an answer as far as the harness can tell, so the
    case is graded and fails on its merits. Degrading it instead would delete the case
    from both arms on the strength of a guess about what the model meant.
    """
    adapter = FakeAdapter({SENT: Canned(text="I need permission", mode="denied")})

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert record.ok
    assert record.failure is None
    assert json.loads((record.run_dir / "timing.json").read_text())["permission_denials"]
    assert (record.run_dir / "transcript.md").read_text() == "I need permission"


def test_a_denied_run_that_delivered_some_of_its_files_is_kept(tmp_path):
    """A partial delivery is a result. Degrading it would drop the case from both arms
    rather than score the miss, and the arm likelier to miss a file is the weaker one,
    so the cases where a skill shows its advantage are the first to go."""
    case = dict(CASE, expected_files=["note.md", "summary.md"])
    sent = runner.compose_prompt(case)
    adapter = FakeAdapter({
        sent: Canned(text="Wrote one of them.", mode="denied", files={"note.md": "  done\n"})
    })

    record = runner.execute(adapter, case, tmp_path / "run-1", model="test-model")

    assert record.ok
    assert record.failure is None


def test_a_denied_run_that_wrote_its_file_without_speaking_is_kept(tmp_path):
    """The shape a run has when its last turn is a tool call rather than a summary.
    Everything scoped to the outputs is answerable, so there is plenty to grade."""
    adapter = FakeAdapter({SENT: Canned(text="", mode="denied", files={"note.md": "  done\n"})})

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert record.ok
    assert record.failure is None


def test_a_denied_run_that_delivered_anyway_is_kept(tmp_path):
    """Runs are spawned under a permission mode that refuses the shell, so a model
    that reaches for it once and then does the work another way is denied a tool and
    still answers. Failing those threw away a third of the calibration sample."""
    adapter = FakeAdapter({
        SENT: Canned(text="Wrote the note.", mode="denied", files={"note.md": "  done\n"})
    })

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert record.ok
    assert record.failure is None
    timing = json.loads((record.run_dir / "timing.json").read_text())
    assert timing["permission_denials"] == ["Write"]
    assert timing["failure"] is None


def test_a_sandbox_that_cannot_be_built_fails_the_run_not_the_iteration(tmp_path):
    case = dict(CASE, files=["absent.md"])

    record = runner.execute(
        make_adapter(), case, tmp_path / "run-1", model="test-model", files_root=tmp_path
    )

    assert not record.ok
    assert record.failure.startswith("sandbox: ")
    assert (record.run_dir / "timing.json").is_file()


def test_an_adapter_error_escapes_rather_than_being_recorded(tmp_path):
    """A missing binary raises ``AdapterError`` instantly, and every later run in the
    iteration would fail the identical way -- so this one is let through rather than
    turned into a per-run failure, which would grind through the whole iteration
    recording the same thing and publish a benchmark of nothing."""
    from skill_eval.adapters import AdapterError

    class Refusing:
        name = "refusing"

        def run(self, spec):
            raise AdapterError("no runtime here")

    with pytest.raises(AdapterError, match="no runtime here"):
        runner.execute(Refusing(), CASE, tmp_path / "run-1", model="test-model")


def test_case_input_files_reach_the_sandbox(tmp_path):
    files_root = tmp_path / "evals"
    (files_root / "files").mkdir(parents=True)
    (files_root / "files" / "draft.md").write_text("draft\n", encoding="utf-8")
    seen = {}

    class Watching(FakeAdapter):
        def run(self, spec):
            seen["files"] = sorted(p.name for p in spec.cwd.iterdir())
            return super().run(spec)

    adapter = Watching({SENT: Canned(text="done")})
    case = dict(CASE, files=["files/draft.md"])
    runner.execute(adapter, case, tmp_path / "run-1", model="m", files_root=files_root)

    assert seen["files"] == ["draft.md", "outputs"]


def test_a_case_runs_both_arms_and_aggregates(tmp_path):
    """The phase 2 gate: one case, two arms, graded and aggregated, no network."""
    adapter = make_adapter()
    bundle = make_bundle(tmp_path)
    iteration = tmp_path / "workspace" / "iteration-1"
    case_dir = workspace.case_dir(iteration, CASE["id"])
    arms = workspace.assign_arms(["with_skill", "without_skill"], Random(7))

    for run_name, config in arms.items():
        staged = bundle if config == "with_skill" else None
        record = runner.execute(
            adapter,
            CASE,
            case_dir / run_name,
            model="test-model",
            skill_bundle=staged,
            skill_name=bundle.name if staged else None,
        )
        grade.write_grading(record.run_dir, grade.grade_case(CASE, record.run_dir))
        # A judging that graded no criterion: only judged runs are scored.
        (record.run_dir / workspace.JUDGE_GRADING).write_text(
            '{"assertion_results": []}', encoding="utf-8"
        )

    workspace.write_manifest(case_dir, "release-note", arms)
    result = benchmark.aggregate(iteration)
    rendered = report.render(result, "iteration-1")

    assert result["baseline"] == "without_skill"
    assert result["cases"]["release-note"]["with_skill"]["passed"] == 3
    assert result["cases"]["release-note"]["without_skill"]["passed"] == 2
    assert result["run_summary"]["delta"]["pass_rate"] > 0
    assert result["cases_incomplete"] == []
    assert "release-note" in rendered


def test_files_left_outside_outputs_are_named_rather_than_lost(tmp_path):
    """A run that writes beside outputs/ has produced nothing the grader can see,
    which is a different fact from having produced nothing at all."""

    class Straying(FakeAdapter):
        def run(self, spec):
            (spec.cwd / "RELEASE-2.3.0.md").write_text("the note\n", encoding="utf-8")
            return super().run(spec)

    adapter = Straying({SENT: Canned(text="saved it")})
    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    timing = json.loads((record.run_dir / "timing.json").read_text())
    assert timing["stray_files"] == ["RELEASE-2.3.0.md"]
    assert not (record.run_dir / "outputs" / "RELEASE-2.3.0.md").exists()


def test_staged_inputs_are_not_reported_as_strays(tmp_path):
    files_root = tmp_path / "evals"
    (files_root / "files").mkdir(parents=True)
    (files_root / "files" / "draft.md").write_text("draft\n", encoding="utf-8")
    case = dict(CASE, files=["files/draft.md"])

    record = runner.execute(
        make_adapter(), case, tmp_path / "run-1", model="m", files_root=files_root
    )

    assert json.loads((record.run_dir / "timing.json").read_text())["stray_files"] == []


def test_a_rerun_is_not_credited_with_the_previous_attempt(tmp_path):
    """The stale outputs would satisfy the assertions and the stale grading.json
    would satisfy the manifest gate that exists to stop exactly that."""
    run_dir = tmp_path / "run-1"
    runner.execute(make_adapter(), CASE, run_dir, model="test-model")
    (run_dir / "grading.json").write_text('{"assertion_results": []}', encoding="utf-8")

    runner.execute(FakeAdapter({SENT: Canned(text="nothing this time")}), CASE, run_dir, model="m")

    assert not (run_dir / "outputs" / "note.md").exists()
    assert not (run_dir / "grading.json").exists()


def test_runtime_output_is_kept_where_the_grader_does_not_look(tmp_path):
    class Noisy(FakeAdapter):
        def run(self, spec):
            return replace(super().run(spec), diagnostics="error: unknown option")

    adapter = Noisy({SENT: Canned(text="the answer")})
    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="m")

    assert (record.run_dir / "transcript.md").read_text() == "the answer"
    assert "unknown option" in (record.run_dir / "runtime.log").read_text()
    searched = grade.searchable_files(record.run_dir)
    assert record.run_dir / "transcript.md" in searched
    assert record.run_dir / "runtime.log" not in searched


def test_an_adapter_that_crashes_is_recorded_not_raised(tmp_path):
    class Crashing:
        name = "crashing"

        def run(self, spec):
            raise RuntimeError("index out of range")

    record = runner.execute(Crashing(), CASE, tmp_path / "run-1", model="m")

    assert record.failure == "adapter: RuntimeError: index out of range"
    assert (record.run_dir / "timing.json").is_file()


def test_a_staging_failure_still_leaves_the_three_artefacts(tmp_path):
    case = dict(CASE, files=["absent.md"])

    record = runner.execute(
        make_adapter(), case, tmp_path / "run-1", model="m", files_root=tmp_path
    )

    assert (record.run_dir / "outputs").is_dir()
    assert (record.run_dir / "transcript.md").is_file()
    timing = json.loads((record.run_dir / "timing.json").read_text())
    assert timing["failure"] == "sandbox: input file not found: absent.md"
    assert "/" not in timing["failure"].split(": ")[-1], "no machine path in a recorded artefact"


def test_output_that_could_not_be_collected_is_named(tmp_path):
    class Sneaky(FakeAdapter):
        def run(self, spec):
            outputs = spec.cwd / "outputs"
            (outputs / "real.md").write_text("mine\n", encoding="utf-8")
            (outputs / "borrowed.md").symlink_to(spec.cwd / "elsewhere.md")
            return super().run(spec)

    adapter = Sneaky({SENT: Canned(text="done")})
    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="m")

    timing = json.loads((record.run_dir / "timing.json").read_text())
    assert timing["outputs"] == "directory"
    assert timing["uncollected"] == ["borrowed.md"]
    assert (record.run_dir / "outputs" / "real.md").is_file()


def test_a_replaced_outputs_directory_is_recorded_rather_than_read_as_empty(tmp_path):
    class Replacing(FakeAdapter):
        def run(self, spec):
            result = super().run(spec)
            outputs = spec.cwd / "outputs"
            shutil.rmtree(outputs)
            outputs.write_text("not a directory any more\n", encoding="utf-8")
            return result

    record = runner.execute(
        Replacing({SENT: Canned(text="done")}), CASE, tmp_path / "run-1", model="m"
    )

    timing = json.loads((record.run_dir / "timing.json").read_text())
    assert timing["outputs"] == "replaced by a file"
