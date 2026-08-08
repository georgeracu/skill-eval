"""One case, both arms, no model in the loop."""

import json
from random import Random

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


def test_a_denied_run_is_degraded_even_though_it_answered(tmp_path):
    adapter = FakeAdapter({SENT: Canned(text="I need permission", mode="denied")})

    record = runner.execute(adapter, CASE, tmp_path / "run-1", model="test-model")

    assert not record.ok
    assert "permission denied" in record.failure
    assert (record.run_dir / "transcript.md").read_text() == "I need permission"


def test_a_sandbox_that_cannot_be_built_fails_the_run_not_the_iteration(tmp_path):
    case = dict(CASE, files=["absent.md"])

    record = runner.execute(
        make_adapter(), case, tmp_path / "run-1", model="test-model", files_root=tmp_path
    )

    assert not record.ok
    assert record.failure.startswith("sandbox: ")
    assert (record.run_dir / "timing.json").is_file()


def test_an_adapter_that_refuses_the_layout_fails_the_run(tmp_path):
    class Refusing:
        name = "refusing"

        def run(self, spec):
            from skill_eval.adapters import AdapterError

            raise AdapterError("no runtime here")

    record = runner.execute(Refusing(), CASE, tmp_path / "run-1", model="test-model")

    assert record.failure == "adapter: no runtime here"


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
