import json
from random import Random

import pytest

from skill_eval import workspace


def make_bundle(tmp_path, name="example-formatter", with_pack=True):
    bundle = tmp_path / name
    bundle.mkdir()
    (bundle / "SKILL.md").write_text("# skill\n", encoding="utf-8")
    if with_pack:
        (bundle / "evals").mkdir()
        (bundle / "evals" / "evals.json").write_text(
            json.dumps({"evals": [{"expected_output": "the answer key"}]}), encoding="utf-8"
        )
    return bundle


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
    assert [p.name for p in workspace.run_dirs(tmp_path, 2)] == ["run-1", "run-2"]


def test_existing_run_dirs_finds_what_is_on_disk(tmp_path):
    for name in ("run-2", "run-1", "notes"):
        (tmp_path / name).mkdir()
    assert [p.name for p in workspace.existing_run_dirs(tmp_path)] == ["run-1", "run-2"]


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


def test_an_input_symlinked_out_of_the_skill_is_refused(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("credentials\n", encoding="utf-8")
    files_root = tmp_path / "skill"
    files_root.mkdir()
    (files_root / "note.md").symlink_to(outside / "secret.txt")

    with pytest.raises(workspace.WorkspaceError, match="resolves outside"):
        workspace.build_sandbox(files_root, ["note.md"])


def test_a_symlink_nested_in_an_input_directory_is_not_dereferenced(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("credentials\n", encoding="utf-8")
    files_root = tmp_path / "skill"
    (files_root / "inputs").mkdir(parents=True)
    (files_root / "inputs" / "link.txt").symlink_to(outside / "secret.txt")

    sandbox = workspace.build_sandbox(files_root, ["inputs"])
    try:
        assert (sandbox.cwd / "inputs" / "link.txt").is_symlink()
    finally:
        workspace.teardown(sandbox)


def test_staged_skill_sits_outside_the_working_directory(tmp_path):
    bundle = make_bundle(tmp_path)
    sandbox = workspace.build_sandbox(skill_bundle=bundle, skill_name="example-formatter")
    try:
        assert (sandbox.skill_dir / "SKILL.md").is_file()
        assert not sandbox.skill_dir.is_relative_to(sandbox.cwd)
    finally:
        workspace.teardown(sandbox)


def test_the_staged_bundle_does_not_carry_the_eval_pack(tmp_path):
    bundle = make_bundle(tmp_path)
    sandbox = workspace.build_sandbox(skill_bundle=bundle, skill_name="example-formatter")
    try:
        assert not (sandbox.skill_dir / "evals").exists()
        assert "the answer key" not in _all_text(sandbox.root)
    finally:
        workspace.teardown(sandbox)


def test_the_staged_directory_name_does_not_give_the_arm_away(tmp_path):
    snapshot = make_bundle(tmp_path, name="skill-snapshot")
    sandbox = workspace.build_sandbox(skill_bundle=snapshot, skill_name="example-formatter")
    try:
        assert sandbox.skill_dir.name == "example-formatter"
        assert "snapshot" not in str(sandbox.skill_dir)
    finally:
        workspace.teardown(sandbox)


def test_staging_a_bundle_without_a_name_is_refused(tmp_path):
    with pytest.raises(workspace.WorkspaceError, match="arm-independent"):
        workspace.build_sandbox(skill_bundle=make_bundle(tmp_path))


def _all_text(root):
    parts = []
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            parts.append(path.read_text(encoding="utf-8", errors="ignore"))
    return "\n".join(parts)


def test_collect_outputs_copies_produced_files(tmp_path):
    sandbox = workspace.build_sandbox()
    try:
        (sandbox.cwd / "outputs" / "nested").mkdir()
        (sandbox.cwd / "outputs" / "nested" / "report.md").write_text("done\n", encoding="utf-8")
        run_dir = tmp_path / "run-1"
        workspace.collect_outputs(sandbox, run_dir)
        copied = run_dir / "outputs" / "nested" / "report.md"
        assert copied.read_text(encoding="utf-8") == "done\n"
    finally:
        workspace.teardown(sandbox)


def test_collect_outputs_does_not_follow_a_link_a_run_planted(tmp_path):
    elsewhere = tmp_path / "elsewhere.md"
    elsewhere.write_text("the answer key\n", encoding="utf-8")
    sandbox = workspace.build_sandbox()
    try:
        (sandbox.cwd / "outputs" / "answer.md").symlink_to(elsewhere)
        run_dir = tmp_path / "run-1"
        workspace.collect_outputs(sandbox, run_dir)
        assert not (run_dir / "outputs" / "answer.md").exists()
    finally:
        workspace.teardown(sandbox)


def test_teardown_removes_the_sandbox():
    sandbox = workspace.build_sandbox()
    workspace.teardown(sandbox)
    assert not sandbox.root.exists()


def graded(case, *run_names):
    for name in run_names:
        (case / name).mkdir(parents=True)
        (case / name / "grading.json").write_text(
            json.dumps({"assertion_results": []}), encoding="utf-8"
        )


def test_manifest_is_refused_before_every_run_is_graded(tmp_path):
    case = tmp_path / "eval-1"
    graded(case, "run-1")
    (case / "run-2").mkdir()
    arms = {"run-1": "with_skill", "run-2": "without_skill"}
    with pytest.raises(workspace.WorkspaceError, match="run-2"):
        workspace.write_manifest(case, "happy-path", arms)
    assert not workspace.manifest_path(case).exists()


def test_the_guard_reads_disk_not_the_arms_the_caller_chose_to_name(tmp_path):
    case = tmp_path / "eval-1"
    graded(case, "run-1")
    (case / "run-2").mkdir()
    with pytest.raises(workspace.WorkspaceError, match="run-2 present but not named"):
        workspace.write_manifest(case, "happy-path", {"run-1": "with_skill"})


def test_an_empty_arm_assignment_is_refused(tmp_path):
    case = tmp_path / "eval-1"
    case.mkdir()
    with pytest.raises(workspace.WorkspaceError, match="no runs at all"):
        workspace.write_manifest(case, "happy-path", {})


def test_a_half_written_grading_file_does_not_count_as_graded(tmp_path):
    case = tmp_path / "eval-1"
    graded(case, "run-1")
    (case / "run-1" / "grading.json").write_text("{ truncated", encoding="utf-8")
    with pytest.raises(workspace.WorkspaceError, match="run-1 not graded"):
        workspace.write_manifest(case, "happy-path", {"run-1": "with_skill"})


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


def test_snapshot_does_not_dereference_links_out_of_the_skill(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("credentials\n", encoding="utf-8")
    skill = tmp_path / "example-formatter"
    skill.mkdir()
    (skill / "SKILL.md").write_text("v1\n", encoding="utf-8")
    (skill / "link.txt").symlink_to(outside / "secret.txt")

    destination = workspace.snapshot(skill, tmp_path / "example-formatter-workspace")
    assert (destination / "link.txt").is_symlink()
