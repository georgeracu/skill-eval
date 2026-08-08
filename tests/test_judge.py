"""The blind judge: what it is shown, what it refuses, and what it writes."""

import json
from random import Random

import pytest

from skill_eval import judge
from skill_eval.adapters import RunResult

CASE = {
    "id": 1,
    "slug": "release-note",
    "prompt": "Format the release note.",
    "expected_output": "A note indented with two spaces.",
}


def make_run(tmp_path, name, answer, files=None):
    run_dir = tmp_path / name
    (run_dir / "outputs").mkdir(parents=True)
    (run_dir / "transcript.md").write_text(answer, encoding="utf-8")
    for relative, content in (files or {}).items():
        (run_dir / "outputs" / relative).write_text(content, encoding="utf-8")
    return run_dir


class Replying:
    """An adapter that returns one prepared reply and remembers what it was asked."""

    name = "replying"
    sandbox = "none"

    def __init__(self, text="", **result):
        self.reply = RunResult(text=text, model="judge-model", **result)
        self.calls = []

    def version(self):
        return "replying"

    def run(self, spec):
        self.calls.append(spec)
        return self.reply


def judged(tmp_path, adapter, order=None):
    runs = {
        "run-1": make_run(tmp_path, "run-1", "I indented with two spaces."),
        "run-2": make_run(tmp_path, "run-2", "I wrote something."),
    }
    order = order or {"run-1": "A", "run-2": "B"}
    return runs, judge.judge_case(adapter, CASE, runs, model="judge-model", order=order)


def test_the_labels_do_not_follow_the_run_numbers():
    seen = {judge.order_labels(["run-1", "run-2"], Random(seed))["run-1"] for seed in range(20)}
    assert seen == {"A", "B"}


def test_the_prompt_names_neither_the_arms_nor_the_case(tmp_path):
    adapter = Replying(text='{"A": {"passed": true}, "B": {"passed": false}}')
    judged(tmp_path, adapter)

    prompt = adapter.calls[0].prompt
    for label in ("with_skill", "without_skill", "old_skill", "release-note", "run-1", "run-2"):
        assert label not in prompt
    assert "## Attempt A" in prompt and "## Attempt B" in prompt


def test_the_judge_is_shown_the_answers_and_the_files(tmp_path):
    run_dir = make_run(tmp_path, "run-1", "Here it is.", {"note.md": "  the note"})
    body = judge.attempt_text(run_dir)

    assert "Here it is." in body
    assert "note.md" in body and "  the note" in body


def test_an_attempt_that_produced_nothing_says_so(tmp_path):
    body = judge.attempt_text(make_run(tmp_path, "run-1", ""))
    assert "(no answer was produced)" in body


def test_both_attempts_are_cut_at_the_same_length(tmp_path):
    long_answer = "x" * (judge.MAX_ATTEMPT_CHARS * 2)
    body = judge.attempt_text(make_run(tmp_path, "run-1", long_answer))

    assert body.endswith(judge.TRUNCATED)
    assert len(body) == judge.MAX_ATTEMPT_CHARS + len(judge.TRUNCATED)


def test_the_judge_never_carries_a_skill(tmp_path):
    adapter = Replying(text='{"A": {"passed": true}, "B": {"passed": false}}')
    judged(tmp_path, adapter)

    assert adapter.calls[0].skill_dir is None
    assert adapter.calls[0].skill_root is None


def test_the_verdicts_come_back_against_the_runs_not_the_labels(tmp_path):
    reply = '{"A": {"passed": false, "reasoning": "no"}, "B": {"passed": true}}'
    adapter = Replying(text=reply)
    runs, judgement = judged(tmp_path, adapter, order={"run-1": "B", "run-2": "A"})

    assert judgement.ok
    assert judgement.verdicts["run-1"].passed is True
    assert judgement.verdicts["run-2"].passed is False


def test_a_fenced_reply_is_still_read(tmp_path):
    reply = '```json\n{"A": {"passed": true}, "B": {"passed": true}}\n```'
    _, judgement = judged(tmp_path, Replying(text=reply))

    assert judgement.ok and all(v.passed for v in judgement.verdicts.values())


def test_a_reply_with_prose_around_the_json_is_still_read(tmp_path):
    reply = 'Here is my grading.\n{"A": {"passed": true}, "B": {"passed": false}}\nHope that helps.'
    _, judgement = judged(tmp_path, Replying(text=reply))

    assert judgement.ok
    assert judgement.verdicts["run-1"].passed is True


@pytest.mark.parametrize("reply", [
    "I could not decide.",
    '{"A": {"passed": true}}',
    '{"A": {"passed": "yes"}, "B": {"passed": false}}',
    "[]",
])
def test_an_unreadable_verdict_fails_the_judgement_rather_than_the_run(tmp_path, reply):
    """Coercing it to a fail would score the run on the judge's formatting, and the
    arm carrying a skill writes the longer answer, so that noise is not evenly spread."""
    _, judgement = judged(tmp_path, Replying(text=reply))

    assert not judgement.ok
    assert judgement.verdicts == {}


def test_a_failed_judging_run_is_not_a_verdict(tmp_path):
    _, judgement = judged(tmp_path, Replying(text="{}", failure="timed out after 900s"))

    assert judgement.failure == "timed out after 900s"


def test_an_adapter_that_crashes_fails_the_judgement(tmp_path):
    class Crashing:
        name = "crashing"

        def run(self, spec):
            raise RuntimeError("no runtime")

    runs = {"run-1": make_run(tmp_path, "run-1", "a"), "run-2": make_run(tmp_path, "run-2", "b")}
    judgement = judge.judge_case(
        Crashing(), CASE, runs, model="m", order={"run-1": "A", "run-2": "B"}
    )

    assert judgement.failure == "adapter: RuntimeError: no runtime"


def test_the_grading_it_writes_has_the_shape_the_aggregate_reads(tmp_path):
    adapter = Replying(text='{"A": {"passed": true, "reasoning": "indented"}, '
                            '"B": {"passed": false, "reasoning": "not indented"}}')
    runs, judgement = judged(tmp_path, adapter)
    judge.write(judgement, CASE, runs)

    written = json.loads((runs["run-1"] / "judge_grading.json").read_text())
    assert written["assertion_results"][0]["passed"] is True
    assert written["assertion_results"][0]["evidence"] == "indented"
    assert written["summary"] == {"passed": 1, "failed": 0, "total": 1, "pass_rate": 1.0}
    assert written["judged_by"] == {"model": "judge-model", "label": "A"}


def test_the_judge_compares_two_attempts_and_refuses_any_other_number():
    with pytest.raises(judge.JudgeError):
        judge.order_labels(["run-1", "run-2", "run-3"], Random(1))


def test_the_order_has_to_describe_the_runs_it_is_given(tmp_path):
    runs = {"run-1": make_run(tmp_path, "run-1", "a"), "run-2": make_run(tmp_path, "run-2", "b")}
    with pytest.raises(judge.JudgeError):
        judge.judge_case(
            Replying(), CASE, runs, model="m", order={"run-1": "A", "run-9": "B"}
        )
