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
