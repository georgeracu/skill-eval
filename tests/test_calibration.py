"""The instrument-reads-true check, and the guards that keep the pair a pair.

``fixtures/calibration/with-conventions`` and ``fixtures/calibration/without-conventions``
hold one skill and its stripped twin: the same name, the same eval pack, the same input
files, the same frontmatter description, and four formatting conventions present in one
body and absent from the other. Pointed at the first, a harness that works reports a
clearly positive delta; pointed at the second, nothing. A flat delta on the first means
the harness is wrong rather than the skill, and every number it has produced so far is
unreadable -- which is why this runs against the real runtime and why it is a command
someone runs deliberately:

    SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s

Each arm runs each case three times, so the command spends thirty-six runs and eighteen
judging calls. ``SKILL_EVAL_CALIBRATION_RUNS`` lowers that, and lowering it below three
makes the twin unreadable rather than merely noisy. One more run, with no judge, checks
that the runtime can find a file in a directory it was not told about.

The model is named rather than inherited for the reason ``iterate --model`` is
required, and it is a choice rather than a formality: a model that declines to load a
skill produces a flat benchmark indistinguishable from a worthless skill.

Both halves carry the same skill name, in directories that differ only above the skill.
The staged directory name reaches the generated plugin manifest and a run can read it,
and a bundle called ``-bare`` tells the one arm that matters most here that it has been
handed a deliberately emptied skill.
"""

import json
import os
import secrets
import shutil
from pathlib import Path

import pytest

from skill_eval import adapters, evalpack, iterate, preflight

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "calibration"
SKILL_NAME = "example-formatter"
FULL = "with-conventions"
BARE = "without-conventions"
HALVES = (FULL, BARE)
MODEL_ENV = "SKILL_EVAL_CALIBRATION_MODEL"
OUT_ENV = "SKILL_EVAL_CALIBRATION_OUT"
RUNS_ENV = "SKILL_EVAL_CALIBRATION_RUNS"
ADAPTER_ENV = "SKILL_EVAL_CALIBRATION_ADAPTER"
JUDGE_ADAPTER_ENV = "SKILL_EVAL_CALIBRATION_JUDGE_ADAPTER"
JUDGE_MODEL_ENV = "SKILL_EVAL_CALIBRATION_JUDGE_MODEL"
TIMEOUT_ENV = "SKILL_EVAL_CALIBRATION_TIMEOUT"
"""The adapter is part of the instrument this check exists to certify.

A calibration that only ever ran on the default runtime would license numbers from a
runtime it never touched. The judge is settable separately and for the opposite reason:
holding it fixed while the runner changes is what makes two runners comparable, so a
local runner can be certified against a judge good enough to grade it. The timeout is
here because a local model is slow enough that the default turns honest slowness into
a degraded run, which this test reads as a failure.
"""

RUNS = 3
"""How many times each arm runs each case.

One is not enough to read the control. Across four measurements at one run per arm the
stripped twin scored +0.111, +0.103, 0.000 and +0.167, and the last of those was a
single case whose baseline had scored 3/6, 3/6 and then 1/6 on identical input. A third
of the mean moving on one draw is larger than the effect the ceiling is meant to bound,
so no threshold can separate the two and choosing one is guesswork dressed up as a gate.
"""

DESCRIPTION = "description: Formats and tidies a Markdown document."
"""Pinned rather than pattern-checked, in both halves.

The description reaches the with-skill arm of both halves, so anything in it that
summarises what the judge grades against lifts the twin as well and the control stops
being a control. An earlier one named heading levels, frontmatter, wrapping and
reporting each change, and was worth 0.111 and then 0.103 to the twin. The guard that
was supposed to catch that looked for the conventions\' wording and passed their
subject; a guard that looks for their subject passes a paraphrase of it. A pinned
literal has no such gap, and a fixture description has no reason to drift.
"""

STRIPPED_BODY = """# example-formatter

## Workflow

1. Read the file the request names.
2. Tidy it up.
3. Save the tidied file to `./outputs/`, keeping its original name.
4. Report what you changed.
"""
"""Pinned for the same reason, from the other side: conventions can arrive in the twin
paraphrased, and then the control quietly stops being one while the symptom -- a
smaller separation -- reads as the skill being weak.

Step 3 is in both halves and is not one of the conventions. Without it the full half told
a run to read, apply and report, and the harness separately told it where to save; a model
following the skill literally edited in place, reported the change correctly and wrote
nothing to ``outputs/``, where every assertion looks. Measured: `frontmatter-tags` came
back 6/18 with the skill against 13/18 without it, on runs whose transcripts show the
conversion done right. Naming the destination in one half only would have handed that half
an instruction the twin lacks, which is the delta this gate measures."""

FULL_BODY = (
    "# example-formatter\n"
    "\n"
    "## Conventions\n"
    "\n"
    "1. A document has one `#` title, and every heading below it sits exactly one level\n"
    "   under its parent: a `#` is followed by `##`, never by `###`.\n"
    "2. Frontmatter tags are a block list, one `- tag` to a line, never an inline array.\n"
    "3. Prose wraps at 80 characters.\n"
    "4. Fenced code blocks and tables are copied through untouched, however long their\n"
    "   lines run.\n"
    "\n"
    "## Workflow\n"
    "\n"
    "1. Read the file the request names.\n"
    "2. Apply the conventions in order: headings, then frontmatter, then wrapping.\n"
    "3. Save the tidied file to `./outputs/`, keeping its original name.\n"
    "4. Report each change on its own line, as `<filename>:<line> - what changed`.\n"
)
"""Pinned for the reason STRIPPED_BODY is pinned, from the other side: nothing pinned
this half, and deleting workflow step 3 from it alone -- the same step STRIPPED_BODY
exists to keep in the bare half -- left every guard in GUARDS passing, worth 6/18 to
13/18 on `frontmatter-tags` by the measurement above. A guard that only pins the bare
body catches half of the fixture the pair depends on."""

CONVENTIONS = ("80 characters", "block list", "one level", "copied through untouched")

MINIMUM_DELTA = 0.20
MAXIMUM_STRIPPED_DELTA = 0.10
SEPARATION = 0.20
"""What counts as an effect, how much the empty bundle is allowed to be worth, and how
far the skill must be clear of it.

The first two measurements put the twin at 0.111 and 0.103 against a ceiling of 0.10,
and I read that as a three-case sample being noisy and raised the threshold. The reading
was half right and the response was wrong twice over. The description was carrying the
conventions\' subject matter into the with-skill arm of both halves and had to go, and
the sample was also too small to bound anything -- so the honest fix was more runs, not
a looser number. Raising a threshold to accommodate variance hides whatever else is in
the variance, which is exactly what happened.

Both failures the gate has to catch are different, so both checks stay. A ceiling
catches a bundle that earns something on its own. A separation catches a harness that
rewards any bundle at all, and it cannot catch the first, because a leak that lifts both
halves equally moves neither delta relative to the other.

If this fails on the twin, look for what reaches the with-skill arm of both halves, then
at the per-case numbers for a case whose baseline is unstable. Raising the threshold is
the move that hid it last time.
"""


def half(name):
    return FIXTURES / name / SKILL_NAME


def tree(name):
    root = half(name)
    return {path.relative_to(root): path for path in sorted(root.rglob("*")) if path.is_file()}


def pack(name):
    return evalpack.load(evalpack.pack_path(half(name)))


def skill_text(name):
    return (half(name) / "SKILL.md").read_text(encoding="utf-8")


def body(name):
    _, _, rest = skill_text(name).partition("---\n")
    _, _, after = rest.partition("\n---\n")
    return after.lstrip("\n")


def both_halves_hold_a_pack_the_harness_accepts():
    for name in HALVES:
        assert pack(name)["evals"]


def the_pair_sits_the_same_cases():
    """The measurement is of the bodies. Cases that drifted apart would compare two
    different tests and read as a difference between the skills."""
    assert pack(FULL)["evals"] == pack(BARE)["evals"]


def the_halves_differ_in_the_body_and_nowhere_else():
    """Every file, not only the two the guards below read.

    The whole bundle is staged into the run, so a companion file, a script or a
    resource added to one half reaches that arm and is compared by nothing. The pair
    is a pair when its only difference is the one under measurement.
    """
    full, bare = tree(FULL), tree(BARE)
    assert sorted(full) == sorted(bare), "the halves no longer hold the same files"
    for relative, path in full.items():
        if relative == Path("SKILL.md"):
            continue
        assert path.read_bytes() == bare[relative].read_bytes(), (
            f"{relative} differs between the halves of the pair"
        )


def the_pair_triggers_on_the_same_pinned_description():
    """The description is what a model reads before deciding to open the body, so a
    weaker one on the twin would make a flat result mean 'never invoked' as easily as
    'an empty bundle earns nothing' -- the two readings the pair exists to separate."""
    for name in HALVES:
        lines = [line.strip() for line in skill_text(name).splitlines()]
        assert DESCRIPTION in lines, f"{name} does not carry the pinned description"


def the_conventions_are_in_one_half_only():
    """Both directions. Stripping the full half would turn the calibration into a null
    experiment that still passes every guard."""
    full, bare = skill_text(FULL), skill_text(BARE)
    for convention in CONVENTIONS:
        assert convention in full, f"the skill no longer states {convention!r}"
        assert convention not in bare, f"the stripped twin states {convention!r}"


def the_stripped_half_is_the_pinned_body():
    assert body(BARE) == STRIPPED_BODY


def the_full_half_is_the_pinned_body():
    """The counterpart to the guard above. Both halves are staged and read by their
    own with-skill arm, so a step dropped from either body is a step that half's run
    never got told -- pinning only one side leaves the other free to drift."""
    assert body(FULL) == FULL_BODY


def neither_half_mentions_the_evaluation():
    """Text about being measured reaches exactly one arm of the comparison, then the
    transcript, then the blind judge. The adapter strips it from the generated plugin
    manifest for the same reason; a fixture must not put it back. Read over every file
    in the bundle, since all of it is staged."""
    for name in HALVES:
        for relative, path in tree(name).items():
            if relative.parts[:1] == (evalpack.PACK_DIR,):
                continue
            text = path.read_text(encoding="utf-8").lower()
            for word in ("eval", "calibrat", "baseline", "harness", "fixture", "skill-eval"):
                assert word not in text, f"{name}/{relative} says {word!r} to one arm"
        for case in pack(name)["evals"]:
            prompt = case["prompt"].lower()
            for word in ("calibrat", "baseline", "harness", "fixture", "skill-eval"):
                assert word not in prompt, f"{name} case {case['id']} says {word!r} to both arms"


GUARDS = (
    both_halves_hold_a_pack_the_harness_accepts,
    the_pair_sits_the_same_cases,
    the_halves_differ_in_the_body_and_nowhere_else,
    the_pair_triggers_on_the_same_pinned_description,
    the_conventions_are_in_one_half_only,
    the_stripped_half_is_the_pinned_body,
    the_full_half_is_the_pinned_body,
    neither_half_mentions_the_evaluation,
)


@pytest.mark.parametrize("guard", GUARDS, ids=lambda guard: guard.__name__)
def test_the_pair_is_a_pair(guard):
    guard()


FIND_PROMPT = (
    "There is one Markdown file somewhere under the current directory. "
    "Find it and reply with only the word written in it."
)


@pytest.mark.calibration
def test_a_run_can_find_a_file_it_was_not_told_about(tmp_path):
    """The fixture pair never needs this: its cases name every file they use. A skill
    that maps an unseen codebase does, and a runtime without a way to list a directory
    scores it flat in both arms -- measured on pi 1.5.2 with ``bash`` denied and no
    list tools, where a run spent 97 turns guessing paths. The path and the word are
    random, so a run that passes listed or searched the tree and read the file."""
    model = _model()
    word = secrets.token_hex(4)
    hidden = tmp_path / secrets.token_hex(3) / secrets.token_hex(3) / f"{secrets.token_hex(3)}.md"
    hidden.parent.mkdir(parents=True)
    hidden.write_text(f"{word}\n", encoding="utf-8")

    result = _adapter().run(
        adapters.RunSpec(
            prompt=FIND_PROMPT,
            cwd=tmp_path,
            model=model,
            timeout_seconds=_timeout(),
        )
    )

    assert not result.failure, f"the discovery run did not finish: {result.failure}"
    assert word in result.text, (
        f"{_adapter().name} did not find a file two directories down: a skill that has to "
        f"explore a codebase will read flat on this runtime. The run replied: {result.text!r}"
    )


@pytest.mark.calibration
def test_the_harness_reads_true_on_a_skill_whose_effect_is_known(tmp_path):
    model = _model()
    for guard in GUARDS:
        guard()

    runs = int(os.environ.get(RUNS_ENV, "").strip() or RUNS)
    measured = {name: measure(name, tmp_path, model, runs) for name in HALVES}
    print(f"\ncalibration ran on {_adapter().name}, judged by {_judge().name}")
    record(measured, tmp_path)
    full, bare = measured[FULL], measured[BARE]

    for name, result in measured.items():
        assert not result["degraded"], f"{name} degraded {result['degraded']}"
        assert not result["judge_failures"], f"{name} could not read {result['judge_failures']}"
        assert not result["cases_incomplete"], (
            f"{name} left {result['cases_incomplete']} out of the aggregate"
        )
        assert "pass_rate" in result["delta"], f"{name} produced no pass-rate delta to read"

    assert full["delta"]["pass_rate"] >= MINIMUM_DELTA, (
        "the skill carrying the conventions did not beat its own baseline by enough to "
        "call an effect: the harness cannot see the thing it was built to measure"
    )
    assert bare["delta"]["pass_rate"] <= MAXIMUM_STRIPPED_DELTA, (
        "the stripped twin earned something over its own baseline, so either an empty "
        "bundle is worth points or something outside the body reaches both halves"
    )
    assert full["delta"]["pass_rate"] - bare["delta"]["pass_rate"] >= SEPARATION, (
        "the stripped twin gained nearly as much as the skill did, so what is being "
        "measured is closer to the presence of a bundle than the content of one"
    )


def measure(name, tmp_path, model, runs):
    """One iteration against the real runtime, on a copy.

    Nothing here asserts: the runs cost real money and the caller records what came
    back before reading it, so a half that comes back unusable still leaves the other
    half\'s numbers on disk.
    """
    skill = tmp_path / name / SKILL_NAME
    shutil.copytree(half(name), skill)
    flight = preflight.run(skill)
    assert not flight.ambient_skill_conflict, (
        f"a skill named {SKILL_NAME} is installed for this user, so both arms have it: "
        f"{flight.ambient_skill_installs}"
    )

    outcome = iterate.run_iteration(
        skill=Path(flight.skill_path),
        workspace_dir=Path(flight.workspace),
        pack=evalpack.load(evalpack.pack_path(Path(flight.skill_path))),
        adapter=_adapter(),
        judge_adapter=_judge(),
        model=model,
        judge_model=os.environ.get(JUDGE_MODEL_ENV, "").strip() or None,
        runs=runs,
        timeout_seconds=_timeout(),
    )
    summary = outcome.benchmark["run_summary"]
    return {
        "with_skill": summary.get("with_skill"),
        "without_skill": summary.get("without_skill"),
        "delta": summary.get("delta", {}),
        "degraded": outcome.degraded,
        "judge_failures": outcome.judge_failures,
        "cases_incomplete": outcome.benchmark["cases_incomplete"],
        "provenance": outcome.benchmark["provenance"],
    }


def _model():
    model = os.environ.get(MODEL_ENV, "").strip()
    if not model:
        pytest.fail(
            f"calibration needs an explicit model: set {MODEL_ENV}. Skipping here would "
            "publish a green suite for a measurement that never ran"
        )
    return model


def _timeout():
    return float(os.environ.get(TIMEOUT_ENV, "").strip() or adapters.DEFAULT_TIMEOUT)


def _adapter():
    return adapters.get(os.environ.get(ADAPTER_ENV, "").strip() or adapters.DEFAULT_ADAPTER)


def _judge():
    """``None`` would mean "wherever the runner ran", which is the wrong default here: the
    point of naming a runner is usually that it is not the one you trust to grade."""
    named = os.environ.get(JUDGE_ADAPTER_ENV, "").strip()
    return adapters.get(named) if named else _adapter()


def record(measured, tmp_path):
    """Somewhere durable if asked, and to the terminal either way: the run costs real
    money, and pytest reaps its temporary directories after a few more."""
    destination = Path(os.environ.get(OUT_ENV, "").strip() or tmp_path)
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "calibration.json"
    path.write_text(json.dumps(measured, indent=2) + "\n", encoding="utf-8")
    print(f"\ncalibration written to {path}; workspaces under {tmp_path}")
    print(json.dumps(measured, indent=2))
