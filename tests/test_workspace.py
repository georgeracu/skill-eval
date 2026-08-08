import json
from random import Random

import pytest

from skill_eval import workspace


def test_workspace_sits_beside_the_skill(tmp_path):
    skill = tmp_path / "example-formatter"
    assert workspace.workspace_for(skill) == tmp_path / "example-formatter-workspace"


def test_next_iteration_counts_from_one(tmp_path):
    assert workspace.next_iteration(tmp_path) == 1
    workspace.iteration_dir(tmp_path, 1).mkdir()
    workspace.iteration_dir(tmp_path, 2).mkdir()
    assert workspace.next_iteration(tmp_path) == 3


def test_next_iteration_ignores_unrelated_directories(tmp_path):
    (tmp_path / "iteration-notes").mkdir()
    (tmp_path / "skill-snapshot").mkdir()
    assert workspace.next_iteration(tmp_path) == 1


def test_case_dirs_are_ordered_numerically(tmp_path):
    for name in ("eval-10", "eval-2", "scratch"):
        (tmp_path / name).mkdir()
    assert [p.name for p in workspace.case_dirs(tmp_path)] == ["eval-2", "eval-10"]


def test_run_directory_names_carry_no_configuration(tmp_path):
    names = [p.name for p in workspace.run_dirs(tmp_path, 2)]
    assert names == ["run-1", "run-2"]


def test_arm_assignment_covers_both_orderings():
    orderings = {
        tuple(workspace.assign_arms(["with_skill", "without_skill"], Random(seed)).items())
        for seed in range(20)
    }
    assert len(orderings) == 2


def test_sandbox_holds_inputs_and_an_empty_outputs(tmp_path):
    files_root = tmp_path / "skill"
    (files_root / "evals" / "files").mkdir(parents=True)
    (files_root / "evals" / "files" / "note.md").write_text("hello\n", encoding="utf-8")

    sandbox = workspace.build_sandbox(files_root, ["evals/files/note.md"])
    try:
        assert (sandbox.cwd / "note.md").read_text(encoding="utf-8") == "hello\n"
        assert list((sandbox.cwd / "outputs").iterdir()) == []
        assert sandbox.skill_dir is None
    finally:
        workspace.teardown(sandbox)


def test_sandbox_flattens_inputs_so_the_skill_layout_does_not_leak(tmp_path):
    files_root = tmp_path / "skill"
    (files_root / "evals" / "files").mkdir(parents=True)
    (files_root / "evals" / "files" / "note.md").write_text("hello\n", encoding="utf-8")

    sandbox = workspace.build_sandbox(files_root, ["evals/files/note.md"])
    try:
        assert not (sandbox.cwd / "evals").exists()
    finally:
        workspace.teardown(sandbox)


def test_colliding_input_basenames_are_refused(tmp_path):
    files_root = tmp_path / "skill"
    for folder in ("a", "b"):
        (files_root / folder).mkdir(parents=True)
        (files_root / folder / "note.md").write_text("x\n", encoding="utf-8")
    with pytest.raises(workspace.WorkspaceError, match="both land at"):
        workspace.build_sandbox(files_root, ["a/note.md", "b/note.md"])


def test_missing_input_file_is_named(tmp_path):
    with pytest.raises(workspace.WorkspaceError, match="input file not found"):
        workspace.build_sandbox(tmp_path, ["nope.md"])


def test_staged_skill_sits_outside_the_working_directory(tmp_path):
    bundle = tmp_path / "example-formatter"
    bundle.mkdir()
    (bundle / "SKILL.md").write_text("# skill\n", encoding="utf-8")

    sandbox = workspace.build_sandbox(skill_bundle=bundle)
    try:
        assert (sandbox.skill_dir / "SKILL.md").is_file()
        assert sandbox.cwd not in sandbox.skill_dir.parents
    finally:
        workspace.teardown(sandbox)


def test_collect_outputs_copies_produced_files(tmp_path):
    sandbox = workspace.build_sandbox()
    try:
        (sandbox.cwd / "outputs" / "report.md").write_text("done\n", encoding="utf-8")
        run_dir = tmp_path / "run-1"
        workspace.collect_outputs(sandbox, run_dir)
        assert (run_dir / "outputs" / "report.md").read_text(encoding="utf-8") == "done\n"
    finally:
        workspace.teardown(sandbox)


def test_teardown_removes_the_sandbox():
    sandbox = workspace.build_sandbox()
    workspace.teardown(sandbox)
    assert not sandbox.root.exists()


def graded(case, *run_names):
    for name in run_names:
        (case / name).mkdir(parents=True)
        (case / name / "grading.json").write_text("{}", encoding="utf-8")


def test_manifest_is_refused_before_every_run_is_graded(tmp_path):
    case = tmp_path / "eval-1"
    graded(case, "run-1")
    (case / "run-2").mkdir()
    arms = {"run-1": "with_skill", "run-2": "without_skill"}
    with pytest.raises(workspace.WorkspaceError, match="run-2"):
        workspace.write_manifest(case, "happy-path", arms)
    assert not workspace.manifest_path(case).exists()


def test_manifest_records_the_slug_and_the_mapping(tmp_path):
    case = tmp_path / "eval-1"
    graded(case, "run-1", "run-2")
    arms = {"run-1": "without_skill", "run-2": "with_skill"}
    path = workspace.write_manifest(case, "happy-path", arms)
    assert json.loads(path.read_text(encoding="utf-8")) == {"slug": "happy-path", **arms}


def test_snapshot_replaces_any_earlier_copy(tmp_path):
    skill = tmp_path / "example-formatter"
    skill.mkdir()
    (skill / "SKILL.md").write_text("v1\n", encoding="utf-8")
    space = tmp_path / "example-formatter-workspace"

    workspace.snapshot(skill, space)
    (skill / "SKILL.md").write_text("v2\n", encoding="utf-8")
    (skill / "extra.md").write_text("new\n", encoding="utf-8")
    destination = workspace.snapshot(skill, space)

    assert (destination / "SKILL.md").read_text(encoding="utf-8") == "v2\n"
    assert (destination / "extra.md").is_file()
