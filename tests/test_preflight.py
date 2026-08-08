import json
from pathlib import Path

import pytest

from skill_eval import evalpack, preflight, workspace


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


def valid_pack(cases=1):
    return {
        "skill_name": "example-formatter",
        "evals": [
            {"id": i, "prompt": f"p{i}", "expected_output": f"e{i}"}
            for i in range(1, cases + 1)
        ],
    }


def test_reports_the_skill_and_a_created_workspace(skill):
    result = preflight.run(skill)
    assert result.skill_name == "example-formatter"
    assert result.workspace == str(skill.parent / "example-formatter-workspace")
    assert result.workspace_created
    assert result.next_iteration == 1
    assert not result.pack_present
    assert not result.snapshot_present


def test_an_existing_workspace_is_reused(skill):
    preflight.run(skill)
    assert not preflight.run(skill).workspace_created


def test_the_workspace_keeps_itself_out_of_the_target_repository(skill):
    """It lands beside a skill that is usually in somebody's repository and fills with
    transcripts and cost figures. A rule in this repository's .gitignore does not
    travel with the harness."""
    space = Path(preflight.run(skill).workspace)
    assert (space / ".gitignore").read_text() == "*\n"


def test_an_existing_workspace_gains_the_ignore_rule(skill):
    space = workspace.workspace_for(skill)
    space.mkdir()
    preflight.run(skill)
    assert (space / ".gitignore").is_file()


def test_next_iteration_follows_the_workspace(skill):
    result = preflight.run(skill)
    workspace.iteration_dir(Path(result.workspace), 1).mkdir()
    assert preflight.run(skill).next_iteration == 2


def test_a_symlinked_target_resolves_to_the_physical_directory(skill, tmp_path):
    link = tmp_path / "link-to-skill"
    link.symlink_to(skill)
    assert preflight.run(link).skill_path == str(skill.resolve())


def test_missing_skill_md_is_a_hard_stop(tmp_path):
    (tmp_path / "not-a-skill").mkdir()
    with pytest.raises(preflight.PreflightError, match="no SKILL.md"):
        preflight.run(tmp_path / "not-a-skill")


def test_a_missing_target_is_a_hard_stop(tmp_path):
    with pytest.raises(preflight.PreflightError, match="not a directory"):
        preflight.run(tmp_path / "nope")


def test_the_home_directory_is_refused():
    with pytest.raises(preflight.PreflightError, match="refusing to treat"):
        preflight.resolve_skill(Path.home())


def test_the_filesystem_root_is_refused():
    with pytest.raises(preflight.PreflightError, match="refusing to treat"):
        preflight.resolve_skill(Path("/"))


def test_an_unwritable_workspace_is_a_hard_stop(skill):
    space = workspace.workspace_for(skill)
    space.mkdir()
    space.chmod(0o500)
    try:
        with pytest.raises(preflight.PreflightError, match="not writable"):
            preflight.run(skill)
    finally:
        space.chmod(0o700)


def test_a_valid_pack_is_counted(skill):
    write_pack(skill, valid_pack(cases=3))
    result = preflight.run(skill)
    assert result.pack_present
    assert result.pack_valid
    assert result.pack_cases == 3
    assert result.pack_error is None


def test_a_malformed_pack_is_reported_not_raised(skill):
    write_pack(skill, {"skill_name": "example-formatter", "evals": []})
    result = preflight.run(skill)
    assert result.pack_present
    assert not result.pack_valid
    assert result.pack_cases is None
    assert "non-empty list" in result.pack_error


def test_a_snapshot_is_reported(skill):
    result = preflight.run(skill)
    workspace.snapshot(skill, Path(result.workspace))
    assert preflight.run(skill).snapshot_present


def test_the_result_serialises_to_json(skill):
    assert json.loads(json.dumps(preflight.run(skill).as_dict()))["skill_name"] == (
        "example-formatter"
    )


def test_a_skill_directory_under_home_is_accepted(skill, monkeypatch):
    monkeypatch.setenv("HOME", str(skill.parent.parent))
    assert preflight.resolve_skill(skill) == skill.resolve()


def test_an_installed_skill_of_the_same_name_is_flagged(skill, monkeypatch, tmp_path):
    """Runs inherit the operator's home, so the baseline arm would have the skill too
    and the harness would compare the skill with itself."""
    home = tmp_path / "home"
    (home / ".claude" / "skills" / skill.name).mkdir(parents=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))

    assert preflight.run(skill).ambient_skill_conflict is True


def test_nothing_installed_is_not_a_conflict(skill, monkeypatch, tmp_path):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path / "empty-home"))
    assert preflight.run(skill).ambient_skill_conflict is False
