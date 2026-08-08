"""The instrument-reads-true check, and the invariants that keep the pair a pair.

``fixtures/example-formatter`` and ``fixtures/example-formatter-bare`` are one skill
and its stripped twin: the same eval pack, the same input files, the same trigger
description, and four formatting conventions present in one body and absent from the
other. Pointed at the first, a harness that works reports a clearly positive delta;
pointed at the second, close to nothing. A flat delta on the first means the harness
is wrong rather than the skill, and every number it has produced so far is
unreadable -- which is why this runs against the real runtime and why it is a
command someone runs deliberately:

    SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s

The model is named rather than inherited for the reason ``iterate --model`` is
required, and it is a choice rather than a formality: a model that declines to load
a skill produces a flat benchmark indistinguishable from a worthless skill.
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

CONVENTIONS = ("80 characters", "block list", "one level", "code fences")


def pack(name):
    return evalpack.load(evalpack.pack_path(FIXTURES / name))


def test_both_halves_of_the_pair_hold_a_pack_the_harness_accepts():
    for name in (FULL, BARE):
        assert pack(name)["evals"]


def test_the_pair_sits_the_same_cases():
    """The measurement is of the bodies. Cases that drifted apart would compare two
    different tests and read as a difference between the skills."""
    assert pack(FULL)["evals"] == pack(BARE)["evals"]


def test_the_pair_stages_the_same_input_files():
    for case in pack(FULL)["evals"]:
        for relative in case["files"]:
            full = (FIXTURES / FULL / relative).read_bytes()
            bare = (FIXTURES / BARE / relative).read_bytes()
            assert full == bare, f"{relative} differs between the halves of the pair"


def test_the_stripped_half_carries_none_of_the_conventions():
    """Including the description, which reaches the model whether or not the body is
    read: a convention left in it would be handed to the arm that is meant to be
    without one."""
    body = (FIXTURES / BARE / "SKILL.md").read_text(encoding="utf-8")
    for convention in CONVENTIONS:
        assert convention not in body, f"the stripped twin still states {convention!r}"


@pytest.mark.calibration
def test_the_harness_reads_true_on_a_skill_whose_effect_is_known(tmp_path):
    model = os.environ.get(MODEL_ENV, "").strip()
    if not model:
        pytest.fail(
            f"calibration needs an explicit model: set {MODEL_ENV}. Skipping here would "
            "publish a green suite for a measurement that never ran"
        )

    measured = {name: measure(name, tmp_path, model) for name in (FULL, BARE)}
    (tmp_path / "calibration.json").write_text(
        json.dumps(measured, indent=2) + "\n", encoding="utf-8"
    )
    print(f"\ncalibration on {model}, workspaces under {tmp_path}")
    print(json.dumps(measured, indent=2))

    full, bare = measured[FULL], measured[BARE]
    for name, result in measured.items():
        assert result["delta"], f"{name} produced no delta to read"

    assert full["delta"]["pass_rate"] > 0, (
        "the skill with the conventions did not beat its own baseline: the harness "
        "cannot see an effect it was built to measure"
    )
    assert full["delta"]["pass_rate"] > bare["delta"]["pass_rate"], (
        "the stripped twin gained as much as the skill did, so what is being measured "
        "is the presence of a bundle rather than the content of one"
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
        "delta": summary.get("delta"),
        "provenance": outcome.benchmark["provenance"],
    }
