"""The design's central claim, tested as properties rather than asserted in prose.

Each of these is something a refactor could break while every other test in the
suite stays green: a label reaching a prompt, the manifest being written a step too
early, the judge's ordering quietly becoming a function of the arm assignment.
"""

import json
from collections import Counter
from dataclasses import replace

import harness
from skill_eval import iterate, judge, runner, workspace

MODEL = "test-model"
LABELS = ("with_skill", "without_skill", "old_skill")
SLUGS = tuple(case["slug"] for case in harness.CASES)


def iteration(tmp_path, adapter=None, **kwargs):
    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    space.mkdir()
    adapter = adapter or harness.Loop(watching=space)
    outcome = iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=harness.PACK,
        adapter=adapter,
        model=MODEL,
        seed="fixed",
        **kwargs,
    )
    return adapter, outcome


def test_no_prompt_carries_a_configuration_label(tmp_path):
    adapter, _ = iteration(tmp_path)

    assert adapter.seen, "the iteration spawned nothing"
    for call in adapter.seen:
        for word in LABELS:
            assert word not in call["prompt"], f"{word!r} reached a prompt"


def test_the_prompt_is_the_case_prompt_and_the_shared_instruction_and_nothing_else(tmp_path):
    """Which is how the slug stays out of it.

    A slug can appear in a prompt -- "Format the changelog entry" is a fair prompt
    for a case called ``changelog`` -- and that is the author writing about the task.
    What must not happen is the harness adding its own name for the case, so the
    property worth holding is that the harness adds one fixed sentence and nothing
    else.
    """
    adapter, _ = iteration(tmp_path)

    sent = {call["prompt"] for call in adapter.seen if "## Attempt A" not in call["prompt"]}
    assert sent == {runner.compose_prompt(case) for case in harness.CASES}


def test_no_path_the_harness_built_carries_a_label_or_a_slug(tmp_path):
    adapter, _ = iteration(tmp_path)

    for call in adapter.seen:
        for word in LABELS + SLUGS:
            assert word not in call["cwd"], f"{word!r} reached a sandbox path"
            assert word not in (call["skill_dir"] or ""), f"{word!r} reached a staged path"


def test_no_run_directory_is_named_after_its_arm(tmp_path):
    _, outcome = iteration(tmp_path)

    for case_dir in workspace.case_dirs(outcome.iteration_dir):
        names = [path.name for path in workspace.existing_run_dirs(case_dir)]
        assert names == ["run-1", "run-2"]


def test_no_artefact_a_run_produced_names_a_configuration(tmp_path):
    """The transcript is graded and the judge reads it, so a label anywhere in the
    run directory is a label in the measurement."""
    _, outcome = iteration(tmp_path)

    for case_dir in workspace.case_dirs(outcome.iteration_dir):
        for run_dir in workspace.existing_run_dirs(case_dir):
            for path in run_dir.rglob("*"):
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
                for word in LABELS:
                    assert word not in text, f"{word!r} is written in {path.name}"


def test_the_manifest_is_not_on_disk_while_its_case_is_being_measured(tmp_path):
    """Inspected from the tree part-way through rather than read off the code: the
    mapping is what the operator must not be able to see, and a manifest written
    one step early is visible to anyone watching the workspace."""
    adapter, outcome = iteration(tmp_path)

    finished = [call["manifests"] for call in adapter.seen]
    assert finished == [[]] * 3 + [["eval-1"]] * 3 + [["eval-1", "eval-2"]] * 3
    assert harness.manifests(outcome.iteration_dir) == ["eval-1", "eval-2", "eval-3"]


def test_the_judge_runs_after_both_attempts_and_not_between_them(tmp_path):
    adapter, _ = iteration(tmp_path)

    kinds = ["judge" if "## Attempt A" in call["prompt"] else "run" for call in adapter.seen]
    assert kinds == ["run", "run", "judge"] * 3


def test_the_label_the_judge_sees_is_independent_of_the_arm(tmp_path):
    """A judge that favours whichever attempt it reads first -- and every model has
    some positional bias -- must spread that bias evenly over the two arms. Drawing
    the labels from the generator that assigned the arms would instead point it at
    the same arm every time."""
    joint = Counter()
    for seed in range(1000):
        arms_rng, labels_rng = iterate.streams(str(seed))
        arms = workspace.assign_arms(["with_skill", "without_skill"], arms_rng)
        order = judge.order_labels(list(arms), labels_rng)
        joint[(arms["run-1"], order["run-1"])] += 1

    assert set(joint) == {
        ("with_skill", "A"), ("with_skill", "B"),
        ("without_skill", "A"), ("without_skill", "B"),
    }
    assert all(200 <= count <= 300 for count in joint.values()), joint
    treated_first = joint[("with_skill", "A")] + joint[("without_skill", "B")]
    assert 450 <= treated_first <= 550, joint


def test_the_two_arms_are_handed_the_same_prompt(tmp_path):
    adapter, _ = iteration(tmp_path)

    runs = [call for call in adapter.seen if "## Attempt A" not in call["prompt"]]
    per_case = Counter(call["prompt"] for call in runs)
    assert sorted(per_case.values()) == [2, 2, 2]


def test_the_staged_bundle_has_the_same_name_in_every_arm_that_carries_one(tmp_path):
    skill = harness.make_skill(tmp_path)
    space = workspace.workspace_for(skill)
    space.mkdir()
    workspace.snapshot(skill, space)
    (workspace.snapshot_path(space) / "SKILL.md").write_text("# older\n", encoding="utf-8")
    adapter = harness.Loop()

    iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=harness.PACK,
        adapter=adapter,
        model=MODEL,
        seed="fixed",
        baseline="snapshot",
    )

    staged = {call["skill_dir"].rsplit("/", 1)[-1] for call in adapter.seen if call["skill_dir"]}
    assert staged == {"example-formatter"}
    assert len([call for call in adapter.seen if call["skill_dir"]]) == 6


ONE_CASE = {"skill_name": "example-formatter", "evals": harness.CASES[:1]}


def draw(tmp_path, index, seed):
    """One whole iteration, returning the arm and the label that run-1 ended up with."""
    root = tmp_path / f"seed-{index}"
    root.mkdir()
    skill = harness.make_skill(root, pack=ONE_CASE)
    space = workspace.workspace_for(skill)
    space.mkdir()
    outcome = iterate.run_iteration(
        skill=skill,
        workspace_dir=space,
        pack=ONE_CASE,
        adapter=harness.Loop(responses=harness.canned(ONE_CASE["evals"])),
        model=MODEL,
        seed=seed,
    )
    case_dir = workspace.case_dir(outcome.iteration_dir, 1)
    recorded = json.loads(workspace.manifest_path(case_dir).read_text())
    judged = json.loads((case_dir / "run-1" / "judge_grading.json").read_text())
    return recorded["run-1"], judged["judged_by"]["label"]


def test_the_orchestrator_randomises_the_arm_and_the_label_independently(tmp_path):
    """Over whole iterations rather than over the three functions composed by hand.

    Composing them in the test leaves the wiring untested, and the wiring is where
    this can go wrong: a treatment always read first, or always staged in run-1,
    passes every other test in the suite.
    """
    joint = Counter(draw(tmp_path, index, str(index)) for index in range(40))

    assert set(joint) == {
        ("with_skill", "A"), ("with_skill", "B"),
        ("without_skill", "A"), ("without_skill", "B"),
    }, joint
    assert all(count >= 5 for count in joint.values()), joint
    treated_first = joint[("with_skill", "A")] + joint[("without_skill", "B")]
    assert 12 <= treated_first <= 28, joint


def test_no_name_in_a_case_directory_pairs_the_arms_before_the_manifest(tmp_path):
    """The one that shipped green. Judging records were first named after the runs
    they graded -- ``judge-1-2.json`` -- and every pair is one run of each arm by
    construction, so the filename said "these two are opposite arms". They appear one
    by one, well before the manifest, which is exactly what this module promises does
    not happen. Nothing here reads the code: it reads the names on disk.
    """
    adapter, outcome = iteration(tmp_path, runs=3)

    for case_dir in workspace.case_dirs(outcome.iteration_dir):
        recorded = json.loads(workspace.manifest_path(case_dir).read_text())
        arms = {name: config for name, config in recorded.items() if workspace.is_run_name(name)}
        opposite = {
            frozenset((left, right))
            for left in arms
            for right in arms
            if arms[left] != arms[right]
        }
        for path in case_dir.iterdir():
            if path.name == workspace.MANIFEST or path.is_dir():
                continue
            numbers = {f"run-{part}" for part in path.stem.split("-") if part.isdigit()}
            assert frozenset(numbers) not in opposite, (
                f"{path.name} names a pair of runs that are opposite arms"
            )


def test_the_manifest_still_waits_when_each_arm_runs_more_than_once(tmp_path):
    """Six runs and three judging calls a case, and the mapping is written after all
    nine or not at all."""
    adapter, outcome = iteration(tmp_path, runs=3)

    finished = [call["manifests"] for call in adapter.seen]
    assert finished == [[]] * 9 + [["eval-1"]] * 9 + [["eval-1", "eval-2"]] * 9



def test_no_run_directory_differs_by_arm_before_the_manifest(tmp_path, monkeypatch):
    """Whether a run loaded the skill differs by arm almost by definition, so it is
    read after the manifest; before it, each arm leaves the same files and the same
    timing fields (#44)."""
    seen = []
    write_manifest = workspace.write_manifest

    def before_the_manifest(case_dir, slug, arms):
        for run_name, config in arms.items():
            run_dir = case_dir / run_name
            files = sorted(path.relative_to(run_dir).as_posix() for path in run_dir.rglob("*"))
            timing = json.loads((run_dir / workspace.TIMING).read_text(encoding="utf-8"))
            seen.append((config, slug, tuple(files), tuple(sorted(timing))))
        return write_manifest(case_dir, slug, arms)

    monkeypatch.setattr(workspace, "write_manifest", before_the_manifest)
    adapter = harness.Loop({
        prompt: replace(reply, activates=True) for prompt, reply in harness.canned().items()
    })
    iteration(tmp_path, adapter=adapter)

    by_arm = {}
    for config, slug, files, fields in seen:
        by_arm.setdefault(config, set()).add((slug, files, fields))
    assert set(by_arm) == {"with_skill", "without_skill"}
    assert by_arm["with_skill"] == by_arm["without_skill"]
    assert all("skill_activated" not in fields for *_, fields in seen)
    assert all("tool_calls" not in fields for *_, fields in seen)
