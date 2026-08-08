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


def fake_home(monkeypatch, home):
    """Both the attribute and the variable: ``Path.home`` answers one and
    ``expanduser`` reads the other, and a manifest may record either kind of path."""
    home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    monkeypatch.setenv("HOME", str(home))
    return home


def install_plugin(home, name, skills):
    """Write the manifest a plugin install leaves behind, and its skills."""
    root = home / "plugins" / name / "1.0.0"
    for skill_name in skills:
        (root / "skills" / skill_name).mkdir(parents=True)
    manifest = home / ".claude" / "plugins" / "installed_plugins.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    existing = json.loads(manifest.read_text()) if manifest.is_file() else {"plugins": {}}
    existing["plugins"][name] = [{"scope": "user", "installPath": str(root)}]
    manifest.write_text(json.dumps(existing), encoding="utf-8")
    return root / "skills" / skills[0]


def test_an_installed_skill_of_the_same_name_is_flagged(skill, monkeypatch, tmp_path):
    """Runs inherit the operator's home, so the baseline arm would have the skill too
    and the harness would compare the skill with itself."""
    home = fake_home(monkeypatch, tmp_path / "home")
    (home / ".claude" / "skills" / skill.name).mkdir(parents=True)

    flight = preflight.run(skill)
    assert flight.ambient_skill_conflict is True
    assert flight.ambient_skill_installs == [str(home / ".claude" / "skills" / skill.name)]


def test_a_skill_installed_as_a_plugin_is_flagged_too(skill, monkeypatch, tmp_path):
    """A plugin's skills reach a run exactly as a user-level skill does, and live
    nowhere near ~/.claude/skills, so looking only there misses the conflict."""
    home = fake_home(monkeypatch, tmp_path / "home")
    installed = install_plugin(home, "toolkit", [skill.name])

    flight = preflight.run(skill)
    assert flight.ambient_skill_conflict is True
    assert flight.ambient_skill_installs == [str(installed)]


def test_a_plugin_carrying_other_skills_is_not_a_conflict(skill, monkeypatch, tmp_path):
    home = fake_home(monkeypatch, tmp_path / "home")
    install_plugin(home, "toolkit", ["something-else"])

    assert preflight.run(skill).ambient_skill_conflict is False


def test_a_manifest_that_cannot_be_read_is_not_a_conflict(skill, monkeypatch, tmp_path):
    """The manifest is someone else's file: a shape the harness does not expect is a
    reason to report nothing, not to fail the run that was asked for."""
    home = fake_home(monkeypatch, tmp_path / "home")
    manifest = home / ".claude" / "plugins" / "installed_plugins.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("[]", encoding="utf-8")

    assert preflight.run(skill).ambient_skill_conflict is False


def test_nothing_installed_is_not_a_conflict(skill, monkeypatch, tmp_path):
    fake_home(monkeypatch, tmp_path / "empty-home")
    flight = preflight.run(skill)
    assert flight.ambient_skill_conflict is False
    assert flight.ambient_skill_installs == []


@pytest.mark.parametrize(
    "manifest",
    [
        '{"plugins": []}',
        '{"plugins": "none"}',
        '{"plugins": {"toolkit": "not-a-list"}}',
        '{"plugins": {"toolkit": [{"installPath": ["/x"]}]}}',
        '{"plugins": {"toolkit": [{"installPath": 7}]}}',
        '{"plugins": {"toolkit": [null]}}',
        "not json at all",
    ],
    ids=lambda m: m[:28],
)
def test_a_manifest_shape_the_harness_did_not_expect_reports_nothing(
    skill, monkeypatch, tmp_path, manifest
):
    """It is someone else's file. A shape the harness does not expect is a reason to
    report no conflict, not to take down the command that was asked for."""
    home = fake_home(monkeypatch, tmp_path / "home")
    path = home / ".claude" / "plugins" / "installed_plugins.json"
    path.parent.mkdir(parents=True)
    path.write_text(manifest, encoding="utf-8")

    assert preflight.run(skill).ambient_skill_conflict is False


def test_a_plugin_recorded_under_a_home_relative_path_is_still_seen(skill, monkeypatch, tmp_path):
    home = fake_home(monkeypatch, tmp_path / "home")
    (home / "plugins" / "toolkit" / "skills" / skill.name).mkdir(parents=True)
    path = home / ".claude" / "plugins" / "installed_plugins.json"
    path.parent.mkdir(parents=True)
    path.write_text(
        json.dumps({"plugins": {"toolkit": [{"installPath": "~/plugins/toolkit"}]}}),
        encoding="utf-8",
    )

    assert preflight.run(skill).ambient_skill_conflict is True

