"""The instrument-reads-true check, and the guards that keep the pair a pair.

``fixtures/example-formatter`` and ``fixtures/example-formatter-bare`` are one skill
and its stripped twin: the same eval pack, the same input files, the same frontmatter
description, and four formatting conventions present in one body and absent from the
other. Pointed at the first, a harness that works reports a clearly positive delta;
pointed at the second, close to nothing. A flat delta on the first means the harness
is wrong rather than the skill, and every number it has produced so far is
unreadable -- which is why this runs against the real runtime and why it is a command
someone runs deliberately:

    SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s

The model is named rather than inherited for the reason ``iterate --model`` is
required, and it is a choice rather than a formality: a model that declines to load a
skill produces a flat benchmark indistinguishable from a worthless skill.
"""

import json
import os
import shutil
from pathlib import Path

import pytest

from skill_eval import adapters, evalpack, iterate, preflight

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
FULL = "example-formatter"
BARE = "example-formatter-bare"
MODEL_ENV = "SKILL_EVAL_CALIBRATION_MODEL"
OUT_ENV = "SKILL_EVAL_CALIBRATION_OUT"

CONVENTIONS = ("80 characters", "block list", "one level", "copied through untouched")

SUBJECTS = ("heading", "frontmatter", "tag", "wrap", "80", "table", "code", "report", "change")
"""What the conventions are about, as opposed to how they are worded. The description
is a trigger and must carry none of it: an earlier one named heading levels,
frontmatter, wrapping and reporting each change, which is the expected outcome the
judge grades against, handed to one arm of both halves of the pair."""

MINIMUM_DELTA = 0.20
SEPARATION = 0.20
"""What counts as an effect, and how far the skill must be clear of its stripped twin.

Both are set by the resolution of the design rather than by the observed numbers.
There are three cases and one run per arm per case, so a single case going a couple of
assertions differently moves the mean pass rate by about a ninth, and the first
measurement showed exactly that: the twin gained 0.111, all of it from one case where
the baseline mangled a table and the twin's arm did not, with the other two dead level.
A threshold under a ninth is asking a three-case sample for a guarantee it cannot give.
Above two of them, a result cannot be one case changing its mind.

The consequence is that the twin is held to a separation rather than to an absolute
ceiling: what the pair can establish at this sample size is that the conventions are
worth more than the bundle, not that the bundle is worth nothing. Repeated runs per
case would narrow it, and this harness does not have them.
"""


def pack(name):
    return evalpack.load(evalpack.pack_path(FIXTURES / name))


def frontmatter(name):
    body = (FIXTURES / name / "SKILL.md").read_text(encoding="utf-8")
    _, _, rest = body.partition("---\n")
    block, _, _ = rest.partition("\n---\n")
    return block


def both_halves_hold_a_pack_the_harness_accepts():
    for name in (FULL, BARE):
        assert pack(name)["evals"]


def the_pair_sits_the_same_cases():
    """The measurement is of the bodies. Cases that drifted apart would compare two
    different tests and read as a difference between the skills."""
    assert pack(FULL)["evals"] == pack(BARE)["evals"]


def the_pair_stages_the_same_input_files():
    for case in pack(FULL)["evals"]:
        for relative in case["files"]:
            full = (FIXTURES / FULL / relative).read_bytes()
            bare = (FIXTURES / BARE / relative).read_bytes()
            assert full == bare, f"{relative} differs between the halves of the pair"


def the_description_is_a_trigger_and_not_the_conventions():
    """Twice measured: with the topics in it, the stripped twin gained 0.111 and then
    0.103 over its own baseline, the second time entirely on judge verdicts."""
    for name in (FULL, BARE):
        described = frontmatter(name).lower()
        for subject in SUBJECTS:
            assert subject not in described, f"{name} describes {subject!r} to both halves"


def the_pair_triggers_on_the_same_description():
    """The description is what a model reads before deciding to open the body, so a
    weaker one on the twin would make a flat result mean 'never invoked' as easily as
    'an empty bundle earns nothing' -- the two readings the pair exists to separate."""
    full = frontmatter(FULL).replace(f"name: {FULL}", "")
    bare = frontmatter(BARE).replace(f"name: {BARE}", "")
    assert full == bare


def the_conventions_are_in_one_half_only():
    """Both directions. Stripping the full half would turn the calibration into a null
    experiment that still passes every guard."""
    full = (FIXTURES / FULL / "SKILL.md").read_text(encoding="utf-8")
    bare = (FIXTURES / BARE / "SKILL.md").read_text(encoding="utf-8")
    for convention in CONVENTIONS:
        assert convention in full, f"the skill no longer states {convention!r}"
        assert convention not in bare, f"the stripped twin states {convention!r}"


def neither_half_mentions_the_evaluation():
    """Text about being measured reaches exactly one arm of the comparison, then the
    transcript, then the blind judge. The adapter strips it from the generated plugin
    manifest for the same reason; a fixture must not put it back."""
    for name in (FULL, BARE):
        body = (FIXTURES / name / "SKILL.md").read_text(encoding="utf-8").lower()
        for word in ("eval", "calibrat", "baseline", "harness", "fixture", "skill-eval"):
            assert word not in body, f"{name} tells one arm it is being measured: {word!r}"


GUARDS = (
    both_halves_hold_a_pack_the_harness_accepts,
    the_pair_sits_the_same_cases,
    the_pair_stages_the_same_input_files,
    the_pair_triggers_on_the_same_description,
    the_description_is_a_trigger_and_not_the_conventions,
    the_conventions_are_in_one_half_only,
    neither_half_mentions_the_evaluation,
)


@pytest.mark.parametrize("guard", GUARDS, ids=lambda guard: guard.__name__)
def test_the_pair_is_a_pair(guard):
    guard()


@pytest.mark.calibration
def test_the_harness_reads_true_on_a_skill_whose_effect_is_known(tmp_path):
    model = os.environ.get(MODEL_ENV, "").strip()
    if not model:
        pytest.fail(
            f"calibration needs an explicit model: set {MODEL_ENV}. Skipping here would "
            "publish a green suite for a measurement that never ran"
        )
    for guard in GUARDS:
        guard()

    measured = {name: measure(name, tmp_path, model) for name in (FULL, BARE)}
    record(measured, tmp_path)
    full, bare = measured[FULL], measured[BARE]
    for name, result in measured.items():
        assert "pass_rate" in result["delta"], f"{name} produced no pass-rate delta to read"

    assert full["delta"]["pass_rate"] >= MINIMUM_DELTA, (
        "the skill carrying the conventions did not beat its own baseline by enough to "
        "call an effect: the harness cannot see the thing it was built to measure"
    )
    assert full["delta"]["pass_rate"] - bare["delta"]["pass_rate"] >= SEPARATION, (
        "the stripped twin gained nearly as much as the skill did, so what is being "
        "measured is closer to the presence of a bundle than the content of one"
    )


def measure(name, tmp_path, model):
    """One iteration against the real runtime, on a copy, with nothing partial in it."""
    skill = tmp_path / name
    shutil.copytree(FIXTURES / name, skill)
    flight = preflight.run(skill)
    assert not flight.ambient_skill_conflict, (
        f"a skill named {name} is installed for this user, so both arms have it"
    )

    outcome = iterate.run_iteration(
        skill=Path(flight.skill_path),
        workspace_dir=Path(flight.workspace),
        pack=evalpack.load(evalpack.pack_path(Path(flight.skill_path))),
        adapter=adapters.get(adapters.DEFAULT_ADAPTER),
        model=model,
    )
    summary = outcome.benchmark["run_summary"]
    assert not outcome.degraded, f"{name} degraded {outcome.degraded}"
    assert not outcome.judge_failures, f"{name} could not read {outcome.judge_failures}"
    assert not outcome.benchmark["cases_incomplete"], (
        f"{name} left {outcome.benchmark['cases_incomplete']} out of the aggregate"
    )
    return {
        "with_skill": summary.get("with_skill"),
        "without_skill": summary.get("without_skill"),
        "delta": summary.get("delta", {}),
        "provenance": outcome.benchmark["provenance"],
    }


def record(measured, tmp_path):
    """Somewhere durable if asked, and to the terminal either way: the run costs real
    money, and pytest reaps its temporary directories after a few more."""
    destination = Path(os.environ.get(OUT_ENV, "").strip() or tmp_path)
    destination.mkdir(parents=True, exist_ok=True)
    path = destination / "calibration.json"
    path.write_text(json.dumps(measured, indent=2) + "\n", encoding="utf-8")
    print(f"\ncalibration written to {path}; workspaces under {tmp_path}")
    print(json.dumps(measured, indent=2))
