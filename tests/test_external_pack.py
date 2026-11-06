"""A pack kept outside the skill, named with --pack.

The calibration fixture runs once from its own ``evals/`` and once from a copy of the
same pack moved out of the skill, through the fake adapter, and the two must score
the same and stage the same inputs. The guards that stop a run being handed its own
assertions each get a case for the external layout.
"""

import json
import os
import shutil
from pathlib import Path

import pytest

import harness
from skill_eval import cli, evalpack, iterate, preflight, report, workspace
from skill_eval.adapters.fake import Canned

FIXTURE = (
    Path(__file__).resolve().parent.parent
    / "fixtures" / "calibration" / "with-conventions" / "example-formatter"
)
MODEL = "test-model"


def default_layout(root):
    skill = root / "default" / "example-formatter"
    shutil.copytree(FIXTURE, skill)
    return skill


def external_layout(root):
    """The fixture with its pack moved to ``evals/example-formatter`` beside ``skills/``,
    and every input file entry rewritten relative to the pack."""
    base = root / "external"
    skill = base / "skills" / "example-formatter"
    pack = base / "evals" / "example-formatter"
    shutil.copytree(FIXTURE, skill)
    pack.parent.mkdir(parents=True)
    shutil.move(skill / "evals", pack)
    data = json.loads((pack / "evals.json").read_text(encoding="utf-8"))
    for case in data["evals"]:
        case["files"] = [entry.removeprefix("evals/") for entry in case.get("files", [])]
    (pack / "evals.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    return skill, pack


class Recording(harness.Loop):
    """Records the bytes of every input staged into a case run's working directory."""

    def __init__(self, cases):
        super().__init__({
            iterate.runner.compose_prompt(case): Canned(
                text="Done.\n{skill}",
                files={name: "formatted\n" for name in case.get("expected_files", [])},
            )
            for case in cases
        })
        self.staged = []

    def run(self, spec):
        if "## Attempt A" not in spec.prompt:
            self.staged.append(sorted(
                (path.name, path.read_bytes())
                for path in Path(spec.cwd).iterdir()
                if path.is_file()
            ))
        return super().run(spec)


def iterate_once(skill, pack_dir=None):
    flight = preflight.run(skill, pack_dir)
    pack = evalpack.load(Path(flight.pack_dir) / "evals.json", flight.pack_external)
    adapter = Recording(pack["evals"])
    outcome = iterate.run_iteration(
        skill=skill,
        workspace_dir=Path(flight.workspace),
        pack=pack,
        pack_dir=flight.external_pack(),
        adapter=adapter,
        model=MODEL,
        seed="fixed",
    )
    return outcome, adapter


def pass_rates(outcome):
    return {
        config: block["pass_rate"]["mean"]
        for config, block in outcome.benchmark["run_summary"].items()
        if isinstance(block, dict) and isinstance(block.get("pass_rate"), dict)
    }


def test_the_calibration_fixture_scores_the_same_from_an_external_pack(tmp_path):
    inside, _ = iterate_once(default_layout(tmp_path))
    skill, pack = external_layout(tmp_path)
    outside, _ = iterate_once(skill, pack)

    assert pass_rates(inside)
    assert pass_rates(outside) == pass_rates(inside)


def test_an_external_pack_stages_the_same_inputs_and_bundle(tmp_path):
    inside, seen_inside = iterate_once(default_layout(tmp_path))
    skill, pack = external_layout(tmp_path)
    outside, seen_outside = iterate_once(skill, pack)

    assert seen_inside.staged and all(seen_inside.staged)
    assert sorted(seen_outside.staged) == sorted(seen_inside.staged)
    assert (
        outside.benchmark["provenance"]["bundle_hash"]
        == inside.benchmark["provenance"]["bundle_hash"]
    )


def test_results_land_in_the_external_pack_and_the_skill_gains_nothing(tmp_path):
    skill, pack = external_layout(tmp_path)
    before = sorted(str(path.relative_to(skill)) for path in skill.rglob("*"))
    outcome, _ = iterate_once(skill, pack)

    assert outcome.results_path == pack / "results" / "iteration-1.md"
    assert outcome.summary_path == pack / "results" / "iteration-1.json"
    assert outcome.results_path.is_file() and outcome.summary_path.is_file()
    assert sorted(str(path.relative_to(skill)) for path in skill.rglob("*")) == before


def test_the_workspace_sits_beside_an_external_pack(tmp_path):
    skill, pack = external_layout(tmp_path)
    flight = preflight.run(skill, pack)

    assert flight.pack_external
    assert Path(flight.workspace) == pack.parent / "example-formatter-workspace"
    assert not (skill.parent / "example-formatter-workspace").exists()


def test_the_default_pack_named_explicitly_is_still_the_default(tmp_path):
    skill = default_layout(tmp_path)
    flight = preflight.run(skill, skill / "evals")

    assert not flight.pack_external
    assert flight.external_pack() is None
    assert Path(flight.workspace) == skill.parent / "example-formatter-workspace"


def test_a_pack_elsewhere_inside_the_skill_is_refused(tmp_path):
    skill = default_layout(tmp_path)
    hidden = skill / "tests"
    shutil.copytree(skill / "evals", hidden)

    with pytest.raises(evalpack.EvalPackError, match="inside the skill"):
        preflight.run(skill, hidden)


def test_a_missing_pack_directory_is_refused(tmp_path):
    skill, pack = external_layout(tmp_path)

    with pytest.raises(evalpack.EvalPackError, match="not a directory"):
        preflight.run(skill, pack.parent / "nowhere")


@pytest.mark.parametrize("entry", ["evals.json", "results/iteration-1.md", "evals/files/a.md"])
def test_validation_refuses_an_input_outside_files(entry):
    pack = {
        "skill_name": "example-formatter",
        "evals": [{"id": 1, "prompt": "p", "expected_output": "e", "files": [entry]}],
    }

    with pytest.raises(evalpack.EvalPackError, match="outside files/"):
        evalpack.validate(pack, external=True)


def test_staging_refuses_an_input_outside_files_without_validation(tmp_path):
    _, pack = external_layout(tmp_path)

    with pytest.raises(workspace.WorkspaceError, match="outside files/"):
        workspace.build_sandbox(files_root=pack, files=["evals.json"], external_pack=True)


def test_a_symlink_from_the_skill_into_the_pack_is_not_staged(tmp_path):
    skill, pack = external_layout(tmp_path)
    os.symlink(pack, skill / "answers")
    os.symlink(pack / "evals.json", skill / "answers.json")

    sandbox = workspace.build_sandbox(skill_bundle=skill, skill_name=skill.name)
    try:
        assert (sandbox.skill_dir / "SKILL.md").is_file()
        assert not os.path.lexists(sandbox.skill_dir / "answers")
        assert not os.path.lexists(sandbox.skill_dir / "answers.json")
    finally:
        workspace.teardown(sandbox)


def test_results_refuse_a_results_link_out_of_the_pack(tmp_path):
    skill, pack = external_layout(tmp_path)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    os.symlink(elsewhere, pack / "results")

    with pytest.raises(report.SkillEvalError, match="refusing to write"):
        report.write_results(skill, "iteration-1", {}, pack)
    assert list(elsewhere.iterdir()) == []


def test_validate_reads_an_external_pack(tmp_path, capsys):
    skill, pack = external_layout(tmp_path)

    assert cli.main(["validate", str(skill), "--pack", str(pack)]) == 0
    assert "3 case(s), schema ok" in capsys.readouterr().out


def test_snapshot_and_feedback_use_the_workspace_beside_the_pack(tmp_path, monkeypatch, capsys):
    skill, pack = external_layout(tmp_path)
    space = pack.parent / "example-formatter-workspace"

    assert cli.main(["snapshot", "--skill", str(skill), "--pack", str(pack)]) == 0
    assert (space / workspace.SNAPSHOT_DIR / "SKILL.md").is_file()

    (space / "iteration-1").mkdir()
    monkeypatch.setattr("sys.stdin", __import__("io").StringIO("looks right\n"))
    assert cli.main([
        "feedback", "--skill", str(skill), "--pack", str(pack), "--iteration", "1",
    ]) == 0
    assert (space / "iteration-1" / "feedback.json").is_file()


@pytest.mark.parametrize("external", [False, True])
def test_the_next_iteration_follows_the_committed_results_in_an_empty_workspace(tmp_path, external):
    if external:
        skill, pack = external_layout(tmp_path)
        results = pack / "results"
    else:
        skill, pack = default_layout(tmp_path), None
        results = skill / "evals" / "results"
    results.mkdir(parents=True, exist_ok=True)
    (results / "iteration-4.md").write_text("committed\n", encoding="utf-8")

    assert preflight.run(skill, pack).next_iteration == 5
    outcome, _ = iterate_once(skill, pack)

    assert outcome.iteration_dir.name == "iteration-5"
    assert (results / "iteration-4.md").read_text(encoding="utf-8") == "committed\n"
