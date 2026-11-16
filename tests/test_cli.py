import json

import pytest

from skill_eval import cli, evalpack, workspace


@pytest.fixture
def skill(tmp_path):
    directory = tmp_path / "example-formatter"
    directory.mkdir()
    (directory / "SKILL.md").write_text("# example-formatter\n", encoding="utf-8")
    return directory


def write_pack(skill, pack):
    path = evalpack.pack_path(skill)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(pack), encoding="utf-8")


def test_no_command_prints_help_and_fails():
    assert cli.main([]) == 1


def test_preflight_prints_json(skill, capsys):
    assert cli.main(["preflight", str(skill)]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["skill_name"] == "example-formatter"
    assert payload["next_iteration"] == 1


def test_preflight_names_a_hard_stop_on_stderr(tmp_path, capsys):
    (tmp_path / "not-a-skill").mkdir()
    assert cli.main(["preflight", str(tmp_path / "not-a-skill")]) == 2
    assert "no SKILL.md" in capsys.readouterr().err


def test_validate_accepts_a_well_formed_pack(skill, capsys):
    write_pack(skill, {
        "skill_name": "example-formatter",
        "evals": [{"id": 1, "prompt": "p", "expected_output": "e"}],
    })
    assert cli.main(["validate", str(skill)]) == 0
    assert "1 case(s), schema ok" in capsys.readouterr().out


def test_validate_refuses_a_malformed_pack(skill, capsys):
    write_pack(skill, {"skill_name": "example-formatter", "evals": [{"id": 1}]})
    assert cli.main(["validate", str(skill)]) == 2
    assert "case 1: prompt" in capsys.readouterr().err


def test_validate_refuses_a_missing_pack(skill, capsys):
    assert cli.main(["validate", str(skill)]) == 2
    assert "eval pack not found" in capsys.readouterr().err


def test_snapshot_copies_the_skill_into_the_workspace(skill, capsys):
    assert cli.main(["snapshot", "--skill", str(skill)]) == 0
    snapshot = workspace.snapshot_path(workspace.workspace_for(skill))
    assert (snapshot / "SKILL.md").read_text(encoding="utf-8") == "# example-formatter\n"
    assert str(snapshot) in capsys.readouterr().out


def test_doctor_reports_a_healthy_adapter(capsys):
    assert cli.main(["doctor", "--adapter", "fake"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["ok"] is True
    assert payload["adapter"] == "fake"


def test_doctor_fails_the_command_when_the_runtime_is_not_usable(monkeypatch, capsys):
    from skill_eval.adapters import Check, Health

    monkeypatch.setattr(
        "skill_eval.adapters.fake.FakeAdapter.check",
        lambda self, model=None: Health("fake", [Check("binary", False, "not on PATH")]),
    )
    assert cli.main(["doctor", "--adapter", "fake"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_doctor_refuses_an_adapter_it_does_not_have(capsys):
    assert cli.main(["doctor", "--adapter", "gemini_cli"]) == 2
    assert "unknown adapter" in capsys.readouterr().err


def test_iterate_runs_the_pack_and_prints_where_it_put_things(tmp_path, monkeypatch, capsys):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "test-model"]) == 0
    printed = json.loads(capsys.readouterr().out)

    assert printed["iteration"] == "iteration-1"
    assert printed["results"].endswith("evals/results/iteration-1.md")
    assert printed["run_summary"]["delta"]["pass_rate"] > 0
    assert printed["cases_degraded"] == []


def test_iterate_passes_the_note_through(tmp_path, monkeypatch, capsys):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main([
        "iterate", "--skill", str(skill), "--model", "test-model",
        "--note", "checking the missing-preflight fix",
    ]) == 0
    results = (skill / "evals" / "results" / "iteration-1.md").read_text(encoding="utf-8")

    assert "checking the missing-preflight fix" in results


def test_iterate_will_not_run_without_being_told_the_model(skill, capsys):
    with pytest.raises(SystemExit):
        cli.main(["iterate", "--skill", str(skill)])
    assert "--model" in capsys.readouterr().err


def test_iterate_warns_when_the_skill_is_installed_for_the_user(tmp_path, monkeypatch, capsys):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())
    installed = tmp_path / "elsewhere" / "skills" / "demo"
    monkeypatch.setattr("skill_eval.preflight.ambient_installs", lambda name: [installed])

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m"]) == 0
    err = capsys.readouterr().err
    assert "installed for this user" in err
    assert str(installed) in err


def test_feedback_records_the_notes_verbatim(tmp_path, monkeypatch, capsys):
    import io

    import harness

    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    workspace.iteration_dir(space, 1).mkdir(parents=True)
    notes = "case 1: the assertion is broken, not the skill.\ncase 2:   leave it.\n"
    monkeypatch.setattr("sys.stdin", io.StringIO(notes))

    assert cli.main(["feedback", "--skill", str(skill), "--iteration", "1"]) == 0
    written = json.loads((workspace.iteration_dir(space, 1) / "feedback.json").read_text())

    assert written["notes"] == notes
    assert written["iteration"] == "iteration-1"
    assert "feedback.json" in capsys.readouterr().out


def test_feedback_refuses_an_iteration_that_does_not_exist(tmp_path, monkeypatch, capsys):
    import io

    import harness

    skill = harness.make_skill(tmp_path)
    workspace.workspace_for(skill).mkdir(exist_ok=True)
    monkeypatch.setattr("sys.stdin", io.StringIO("some notes"))

    assert cli.main(["feedback", "--skill", str(skill), "--iteration", "4"]) == 2
    assert "no such iteration" in capsys.readouterr().err


def test_feedback_refuses_to_write_nothing(tmp_path, monkeypatch, capsys):
    import io

    import harness

    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    workspace.iteration_dir(space, 1).mkdir(parents=True)
    monkeypatch.setattr("sys.stdin", io.StringIO("   \n"))

    assert cli.main(["feedback", "--skill", str(skill), "--iteration", "1"]) == 2
    assert "refusing to write an empty feedback file" in capsys.readouterr().err
    assert not (workspace.iteration_dir(space, 1) / "feedback.json").exists()


def test_feedback_will_not_overwrite_notes_that_are_already_there(tmp_path, monkeypatch, capsys):
    import io

    import harness

    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    iteration = workspace.iteration_dir(space, 1)
    iteration.mkdir(parents=True)
    (iteration / "feedback.json").write_text('{"notes": "the first pass"}', encoding="utf-8")
    monkeypatch.setattr("sys.stdin", io.StringIO("the second pass"))

    assert cli.main(["feedback", "--skill", str(skill), "--iteration", "1"]) == 2
    assert "already holds notes" in capsys.readouterr().err
    assert "the first pass" in (iteration / "feedback.json").read_text()


def test_iterate_passes_the_run_count_through(tmp_path, monkeypatch):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m", "--runs", "2"]) == 0

    benchmark = json.loads(
        (workspace.workspace_for(skill) / "iteration-1" / "benchmark.json").read_text()
    )
    assert benchmark["provenance"]["runs_per_arm"] == 2


def test_iterate_refuses_to_start_on_a_failed_preflight_probe(tmp_path, monkeypatch, capsys):
    import harness
    from skill_eval.adapters import Check, Health

    skill = harness.make_skill(tmp_path)

    class Unhealthy(harness.Loop):
        def check(self, model=None):
            return Health(self.name, [Check("structured output", False, "probe failed")])

    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: Unhealthy())

    assert cli.main([
        "iterate", "--skill", str(skill), "--model", "m", "--preflight-probe",
    ]) == 2
    assert "preflight-probe failed" in capsys.readouterr().err


def test_iterate_prints_a_spend_estimate_line_before_any_run(tmp_path, monkeypatch, capsys):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m"]) == 0
    err = capsys.readouterr().err

    assert any(line.startswith("spend estimate:") for line in err.splitlines())


def test_iterate_passes_the_parallel_setting_through(tmp_path, monkeypatch):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main([
        "iterate", "--skill", str(skill), "--model", "m", "--runs", "2", "--parallel", "2",
    ]) == 0

    benchmark = json.loads(
        (workspace.workspace_for(skill) / "iteration-1" / "benchmark.json").read_text()
    )
    assert benchmark["provenance"]["parallel"] == 2


def test_progress_lines_stay_whole_under_parallel_execution(tmp_path, monkeypatch, capsys):
    """Two threads writing progress at once must never merge into one garbled line."""
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main([
        "iterate", "--skill", str(skill), "--model", "m", "--runs", "4", "--parallel", "4",
    ]) == 0
    err = capsys.readouterr().err

    for line in err.splitlines():
        assert line.count(":") <= 1, f"a line looks merged with another: {line!r}"
        assert line.startswith(("case ", "spend estimate:")), \
            f"a line looks merged with another: {line!r}"


def test_iterate_prints_progress_on_stderr_and_keeps_stdout_pure_json(
    tmp_path, monkeypatch, capsys
):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "test-model"]) == 0
    captured = capsys.readouterr()

    printed = json.loads(captured.out)
    assert printed["iteration"] == "iteration-1"
    assert captured.err.strip()
    for line in captured.err.splitlines():
        assert "with_skill" not in line
        assert "without_skill" not in line


def test_iterate_passes_the_judge_timeout_through(tmp_path, monkeypatch):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main([
        "iterate", "--skill", str(skill), "--model", "m", "--judge-timeout", "45",
    ]) == 0

    benchmark = json.loads(
        (workspace.workspace_for(skill) / "iteration-1" / "benchmark.json").read_text()
    )
    assert benchmark["provenance"]["judge_timeout_seconds"] == 45.0
    assert benchmark["provenance"]["timeout_seconds"] == 900.0


def test_iterate_can_run_bare_because_that_is_the_way_out_of_an_ambient_conflict(tmp_path):
    """`preflight` reports the conflict and `doctor` names what reaches a run, but the
    remedy both of them point at was only reachable from `doctor`, so the one confound
    that makes a working skill read as worthless had no fix inside the command that
    measures."""
    import harness

    skill = harness.make_skill(tmp_path)
    asked = {}

    def build(name, **kwargs):
        asked.update(kwargs)
        return harness.Loop()

    import skill_eval.adapters as adapters

    original = adapters.get
    adapters.get = build
    try:
        assert cli.main(["iterate", "--skill", str(skill), "--model", "m", "--bare"]) == 0
    finally:
        adapters.get = original

    assert asked == {"bare": True}


def test_a_bare_iteration_says_so_in_its_provenance(tmp_path):
    """Two results files claiming the same sandbox invite the comparison the provenance
    block exists to refuse: a bare run met nothing but the staged bundle, an inherited one
    met whatever the operator has installed."""
    from skill_eval.adapters.claude_code import ClaudeCodeAdapter

    assert "bare" not in ClaudeCodeAdapter().sandbox
    assert ClaudeCodeAdapter(bare=True).sandbox.endswith("+ bare")


def test_an_adapter_with_no_bare_mode_is_refused_rather_than_run_without_it(tmp_path):
    import harness

    skill = harness.make_skill(tmp_path)
    assert cli.main(["iterate", "--skill", str(skill), "--model", "m", "--bare",
                     "--adapter", "fake"]) == 2


def test_doctor_reports_whether_the_harness_is_reachable_by_name(monkeypatch, capsys):
    monkeypatch.setattr("shutil.which", lambda name: None)
    assert cli.main(["doctor", "--adapter", "fake"]) == 0
    payload = json.loads(capsys.readouterr().out)
    harness = next(check for check in payload["checks"] if check["name"] == "harness")
    assert harness["ok"] is True
    assert "not reachable by name" in harness["detail"]


def test_iterate_surfaces_an_adapter_error_as_a_clean_refusal_not_a_traceback(
    tmp_path, monkeypatch, capsys
):
    import harness
    from skill_eval.adapters import AdapterError

    skill = harness.make_skill(tmp_path)

    class Unreachable(harness.Loop):
        def run(self, spec):
            raise AdapterError("claude is not on PATH; run skill-eval doctor")

    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: Unreachable())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "test-model"]) == 2
    assert "error: claude is not on PATH" in capsys.readouterr().err


def test_iterate_names_the_resume_command_when_the_judge_fails(tmp_path, monkeypatch, capsys):
    """An outage that failed every judge call was committed as a miss and a fresh
    iteration paid for, because nothing at the point of failure named the repair."""
    import harness
    from skill_eval.adapters import RunResult

    class Mumbling(harness.Loop):
        def judge(self, spec):
            return RunResult(text="I would rather not say.", model=spec.model)

    harness.make_skill(tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: Mumbling())

    assert cli.main([
        "iterate", "--skill", harness.SKILL_NAME, "--model", "m", "--judge-model", "j",
        "--runs", "2", "--note", "not repeated",
    ]) == 0
    err = capsys.readouterr().err
    expected = (
        f"skill-eval iterate --skill {harness.SKILL_NAME} --model m --adapter claude_code "
        "--baseline none --runs 2 --parallel 1 --timeout 900 --judge-timeout 180 "
        "--judge-model j --iteration 1"
    )

    assert f"resume with: {expected}\n" in err
    results = (tmp_path / harness.SKILL_NAME / "evals" / "results" / "iteration-1.md").read_text()
    assert f"**Resume:** `{expected}`" in results
    assert str(tmp_path) not in results


def test_iterate_names_no_resume_command_when_nothing_failed(tmp_path, monkeypatch, capsys):
    import harness

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: harness.Loop())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m"]) == 0

    assert "resume with" not in capsys.readouterr().err
    assert "**Resume:**" not in (skill / "evals" / "results" / "iteration-1.md").read_text()


def test_an_abort_after_the_state_is_written_names_the_resume_command(
    tmp_path, monkeypatch, capsys
):
    import harness
    from skill_eval.adapters import AdapterError

    class Vanishing(harness.Loop):
        def run(self, spec):
            raise AdapterError("claude is not on PATH; run skill-eval doctor")

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: Vanishing())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m"]) == 2
    err = capsys.readouterr().err

    assert "error: claude is not on PATH" in err
    assert "resume with: skill-eval iterate" in err
    assert "--iteration 1\n" in err


def test_a_judge_outage_exits_2_with_the_resume_command(tmp_path, monkeypatch, capsys):
    import harness
    from skill_eval.adapters import RunResult

    class JudgeDown(harness.Loop):
        def judge(self, spec):
            return RunResult(failure="exit 1", exit_code=1, model=spec.model)

    skill = harness.make_skill(tmp_path)
    monkeypatch.setattr("skill_eval.adapters.get", lambda name, **kw: JudgeDown())

    assert cli.main(["iterate", "--skill", str(skill), "--model", "m"]) == 2
    captured = capsys.readouterr()

    assert "error: judging failed 3 pairs in a row with 'exit 1'" in captured.err
    assert "--iteration 1\n" in captured.err
    assert captured.out == ""
