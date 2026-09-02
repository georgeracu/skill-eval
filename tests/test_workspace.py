import json
import os
import shutil
import tempfile
from pathlib import Path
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


def test_a_symlink_nested_in_an_input_directory_is_dropped(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("credentials\n", encoding="utf-8")
    files_root = tmp_path / "skill"
    (files_root / "inputs").mkdir(parents=True)
    (files_root / "inputs" / "link.txt").symlink_to(outside / "secret.txt")
    (files_root / "inputs" / "kept.md").write_text("fine\n", encoding="utf-8")

    sandbox = workspace.build_sandbox(files_root, ["inputs"])
    try:
        assert not (sandbox.cwd / "inputs" / "link.txt").exists()
        assert (sandbox.cwd / "inputs" / "kept.md").is_file()
    finally:
        workspace.teardown(sandbox)


def test_a_relative_link_within_an_input_directory_survives(tmp_path):
    files_root = tmp_path / "skill"
    (files_root / "inputs").mkdir(parents=True)
    (files_root / "inputs" / "real.md").write_text("content\n", encoding="utf-8")
    (files_root / "inputs" / "alias.md").symlink_to("real.md")

    sandbox = workspace.build_sandbox(files_root, ["inputs"])
    try:
        alias = sandbox.cwd / "inputs" / "alias.md"
        assert alias.is_symlink()
        assert alias.read_text(encoding="utf-8") == "content\n"
    finally:
        workspace.teardown(sandbox)


def test_an_input_inside_the_pack_is_refused(tmp_path):
    files_root = tmp_path / "skill"
    (files_root / "evals").mkdir(parents=True)
    (files_root / "evals" / "evals.json").write_text("{}", encoding="utf-8")
    with pytest.raises(workspace.WorkspaceError, match="inside the pack"):
        workspace.build_sandbox(files_root, ["evals/evals.json"])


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


def test_a_link_in_the_bundle_cannot_smuggle_the_pack_back_in(tmp_path):
    bundle = make_bundle(tmp_path)
    (bundle / "docs").mkdir()
    (bundle / "docs" / "reference.json").symlink_to(bundle / "evals" / "evals.json")

    sandbox = workspace.build_sandbox(skill_bundle=bundle, skill_name="example-formatter")
    try:
        assert not (sandbox.skill_dir / "docs" / "reference.json").exists()
        assert "the answer key" not in _all_text(sandbox.root)
    finally:
        workspace.teardown(sandbox)


def test_only_the_top_level_pack_is_stripped_from_the_bundle(tmp_path):
    bundle = make_bundle(tmp_path)
    (bundle / "reference" / "evals").mkdir(parents=True)
    (bundle / "reference" / "evals" / "guide.md").write_text("how to\n", encoding="utf-8")
    (bundle / "lib").mkdir()
    (bundle / "lib" / "evals").write_text("a file, not the pack\n", encoding="utf-8")

    sandbox = workspace.build_sandbox(skill_bundle=bundle, skill_name="example-formatter")
    try:
        assert (sandbox.skill_dir / "reference" / "evals" / "guide.md").is_file()
        assert (sandbox.skill_dir / "lib" / "evals").is_file()
        assert not (sandbox.skill_dir / "evals").exists()
    finally:
        workspace.teardown(sandbox)


def test_the_staged_bundle_carries_one_timestamp(tmp_path):
    bundle = make_bundle(tmp_path)
    (bundle / "recent.md").write_text("edited just now\n", encoding="utf-8")
    import os
    os.utime(bundle / "SKILL.md", (1000, 1000))

    sandbox = workspace.build_sandbox(skill_bundle=bundle, skill_name="example-formatter")
    try:
        times = {p.stat().st_mtime for p in sandbox.skill_dir.rglob("*")}
        assert times == {workspace.STAGED_MTIME}
    finally:
        workspace.teardown(sandbox)


def _all_text(root):
    """Follows links deliberately: a live link to the pack is the leak, not a decoy."""
    parts = []
    for path in root.rglob("*"):
        if path.is_file():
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


def plant(sandbox, elsewhere, kind):
    outputs = sandbox.cwd / "outputs"
    if kind == "symlinked file":
        (outputs / "answer.md").symlink_to(elsewhere)
    elif kind == "symlinked subdirectory":
        (outputs / "sub").symlink_to(elsewhere.parent, target_is_directory=True)
    elif kind == "replaced outputs directory":
        outputs.rmdir()
        outputs.symlink_to(elsewhere.parent, target_is_directory=True)
    elif kind == "hardlink":
        import os
        os.link(elsewhere, outputs / "answer.md")


@pytest.mark.parametrize(
    "kind",
    ["symlinked file", "symlinked subdirectory", "replaced outputs directory", "hardlink"],
)
def test_collect_outputs_grades_no_file_a_run_only_borrowed(tmp_path, kind):
    elsewhere = tmp_path / "elsewhere" / "someone-elses-work.md"
    elsewhere.parent.mkdir()
    elsewhere.write_text("the answer key\n", encoding="utf-8")

    sandbox = workspace.build_sandbox()
    try:
        plant(sandbox, elsewhere, kind)
        run_dir = tmp_path / "run-1"
        workspace.collect_outputs(sandbox, run_dir)
        collected = [p for p in (run_dir / "outputs").rglob("*") if p.is_file()]
        assert collected == [], f"{kind} leaked {collected}"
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


@pytest.mark.parametrize(
    "payload", ["{ truncated", "5", "null", '{"assertion_results": null}', '{"other": []}']
)
def test_a_file_that_is_not_a_grading_does_not_count_as_graded(tmp_path, payload):
    case = tmp_path / "eval-1"
    graded(case, "run-1")
    (case / "run-1" / "grading.json").write_text(payload, encoding="utf-8")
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


def test_the_snapshot_directory_name_is_refused_as_a_staged_name(tmp_path):
    bundle = make_bundle(tmp_path)
    with pytest.raises(workspace.WorkspaceError, match="hand the run its arm"):
        workspace.build_sandbox(skill_bundle=bundle, skill_name=workspace.SNAPSHOT_DIR)


@pytest.mark.parametrize("name", ["../elsewhere", "nested/name", "."])
def test_a_staged_name_must_be_a_plain_directory_name(tmp_path, name):
    bundle = make_bundle(tmp_path)
    with pytest.raises(workspace.WorkspaceError, match="plain directory name"):
        workspace.build_sandbox(skill_bundle=bundle, skill_name=name)


def test_a_failed_staging_leaves_no_temporary_tree_behind(tmp_path):
    before = set(Path(tempfile.gettempdir()).glob("skill-eval-*"))

    with pytest.raises(workspace.WorkspaceError):
        workspace.build_sandbox(tmp_path, ["absent.md"])

    assert set(Path(tempfile.gettempdir()).glob("skill-eval-*")) == before


def test_a_missing_input_is_named_without_a_machine_path(tmp_path):
    with pytest.raises(workspace.WorkspaceError) as raised:
        workspace.build_sandbox(tmp_path, ["absent.md"])
    assert str(raised.value) == "input file not found: absent.md"


def test_collection_reports_what_it_refused(tmp_path):
    sandbox = workspace.build_sandbox()
    try:
        outputs = sandbox.cwd / "outputs"
        (outputs / "real.md").write_text("mine\n", encoding="utf-8")
        (outputs / "linked.md").symlink_to(tmp_path / "elsewhere.md")
        (outputs / "sub").symlink_to(tmp_path)

        collected = workspace.collect_outputs(sandbox, tmp_path / "run-1")

        assert collected.state == "directory"
        assert collected.uncollected == ["linked.md", "sub/"]
        assert [p.name for p in collected.destination.iterdir()] == ["real.md"]
    finally:
        workspace.teardown(sandbox)


def test_a_replaced_outputs_directory_is_named(tmp_path):
    sandbox = workspace.build_sandbox()
    try:
        shutil.rmtree(sandbox.cwd / "outputs")
        (sandbox.cwd / "outputs").symlink_to(tmp_path)

        collected = workspace.collect_outputs(sandbox, tmp_path / "run-1")

        assert collected.state == "replaced by a symlink"
    finally:
        workspace.teardown(sandbox)


def test_an_arm_assignment_can_repeat_each_configuration(tmp_path):
    arms = workspace.assign_arms(["with_skill", "without_skill"], Random(7), runs=3)

    assert len(arms) == 6
    assert sorted(arms.values()) == sorted(["with_skill", "without_skill"] * 3)
    assert sorted(arms) == [f"run-{n}" for n in range(1, 7)]


def test_an_arm_assignment_needs_at_least_one_run(tmp_path):
    with pytest.raises(workspace.WorkspaceError):
        workspace.assign_arms(["with_skill", "without_skill"], Random(1), runs=0)


def test_hash_tree_ignores_mtime(tmp_path):
    tree = tmp_path / "skill"
    (tree / "evals").mkdir(parents=True)
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    first = workspace.hash_tree(tree)

    os.utime(tree / "SKILL.md", (0, 0))

    assert workspace.hash_tree(tree) == first


def test_hash_tree_changes_with_content(tmp_path):
    tree = tmp_path / "skill"
    tree.mkdir()
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    first = workspace.hash_tree(tree)

    (tree / "SKILL.md").write_text("# y\n", encoding="utf-8")

    assert workspace.hash_tree(tree) != first


def test_hash_tree_excludes_the_pack_directory_at_the_root(tmp_path):
    tree = tmp_path / "skill"
    (tree / "evals").mkdir(parents=True)
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    before = workspace.hash_tree(tree)

    (tree / "evals" / "evals.json").write_text("{}\n", encoding="utf-8")

    assert workspace.hash_tree(tree) == before


def test_hash_tree_does_not_ignore_a_nested_evals_directory(tmp_path):
    """Only the pack at the bundle's own root is excluded; an unrelated evals/
    deeper in the tree is part of the skill's content."""
    tree = tmp_path / "skill"
    (tree / "reference" / "evals").mkdir(parents=True)
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    before = workspace.hash_tree(tree)

    (tree / "reference" / "evals" / "notes.md").write_text("x\n", encoding="utf-8")

    assert workspace.hash_tree(tree) != before


def test_hash_tree_changes_when_a_symlinked_file_is_repointed(tmp_path):
    tree = tmp_path / "skill"
    tree.mkdir()
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    (tree / "a.txt").write_text("content A\n", encoding="utf-8")
    (tree / "b.txt").write_text("content B\n", encoding="utf-8")
    link = tree / "linked.txt"
    link.symlink_to("a.txt")
    first = workspace.hash_tree(tree)

    link.unlink()
    link.symlink_to("b.txt")

    assert workspace.hash_tree(tree) != first


def test_hash_tree_is_equal_for_two_trees_whose_symlinks_share_a_target(tmp_path):
    for name in ("one", "two"):
        tree = tmp_path / name
        tree.mkdir()
        (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
        (tree / "a.txt").write_text("content A\n", encoding="utf-8")
        (tree / "linked.txt").symlink_to("a.txt")

    assert workspace.hash_tree(tmp_path / "one") == workspace.hash_tree(tmp_path / "two")


def test_hash_tree_changes_when_a_symlinked_directory_is_repointed(tmp_path):
    tree = tmp_path / "skill"
    (tree / "dir-a").mkdir(parents=True)
    (tree / "dir-a" / "f.txt").write_text("a\n", encoding="utf-8")
    (tree / "dir-b").mkdir(parents=True)
    (tree / "dir-b" / "f.txt").write_text("b\n", encoding="utf-8")
    (tree / "SKILL.md").write_text("# x\n", encoding="utf-8")
    link = tree / "linked-dir"
    link.symlink_to("dir-a")
    first = workspace.hash_tree(tree)

    link.unlink()
    link.symlink_to("dir-b")

    assert workspace.hash_tree(tree) != first


def test_hash_file_changes_with_content(tmp_path):
    path = tmp_path / "evals.json"
    path.write_text("{}\n", encoding="utf-8")
    first = workspace.hash_file(path)

    path.write_text('{"a": 1}\n', encoding="utf-8")

    assert workspace.hash_file(path) != first


def test_a_recorded_note_reads_back(tmp_path):
    iteration = tmp_path / "iteration-1"
    iteration.mkdir()
    workspace.record_note(iteration, "testing the missing-preflight fix")

    assert workspace.read_note(iteration) == "testing the missing-preflight fix"


def test_no_note_file_is_written_when_none_is_given(tmp_path):
    iteration = tmp_path / "iteration-1"
    iteration.mkdir()
    workspace.record_note(iteration, None)

    assert workspace.read_note(iteration) is None
    assert not (iteration / workspace.NOTE).exists()


def test_a_later_note_overwrites_the_recorded_one(tmp_path):
    iteration = tmp_path / "iteration-1"
    iteration.mkdir()
    workspace.record_note(iteration, "first")
    workspace.record_note(iteration, "second")

    assert workspace.read_note(iteration) == "second"


def test_run_numbers_sort_by_number_and_not_by_name():
    names = [f"run-{n}" for n in (2, 10, 1)]
    assert sorted(names, key=workspace.run_index) == ["run-1", "run-2", "run-10"]

