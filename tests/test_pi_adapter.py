"""The pi adapter, over recorded streams rather than a running model.

The stream shapes built here were captured from pi 0.84.1 against a local qwen3.6, then
cut down to the events the adapter reads. ``fixtures/pi/`` holds a whole stream and its
saved session from pi 1.5.2 against ``ollama/ornith-1.5:35b``, with the working
directory renamed.
"""

import json
import shutil
from pathlib import Path

import pytest

from skill_eval.adapters import AdapterError, RunResult, RunSpec, get
from skill_eval.adapters.pi import (
    DENY_SHELL,
    ISOLATION,
    LIST_TOOLS,
    SESSIONS,
    THINKING,
    PiAdapter,
    session_tool_calls,
)

FIXTURES = Path(__file__).parent / "fixtures" / "pi"
SESSION_ID = "09a2f57b-a0e2-4696-a3f8-333577ceb276"

STUB = """#!/bin/sh
case "$1" in
  --version) echo "0.84.1" ;;
  *)
    printf '%s\n' "$@" > "$PWD/argv.txt"
    cat > "$PWD/stdin.txt"
    cat "$PWD/response.jsonl"
    ;;
esac
"""


def stub_binary(tmp_path, reply="ok"):
    path = tmp_path / "pi-stub"
    path.write_text(STUB, encoding="utf-8")
    path.chmod(0o755)
    (tmp_path / "response.jsonl").write_text(stream(assistant(text=reply)), encoding="utf-8")
    return PiAdapter(binary=str(path))


def stream(*events) -> str:
    return "".join(json.dumps(event) + "\n" for event in events)


def assistant(
    text=None,
    thinking=None,
    tool=None,
    stop="stop",
    inp=100,
    out=20,
    cost=None,
    cache_read=None,
    cache_write=None,
):
    content = []
    if thinking:
        content.append({"type": "thinking", "thinking": thinking})
    if tool:
        content.append({"type": "toolCall", "id": "c1", "name": tool, "arguments": {}})
    if text:
        content.append({"type": "text", "text": text})
    usage = {"input": inp, "output": out}
    if cache_read is not None:
        usage["cacheRead"] = cache_read
    if cache_write is not None:
        usage["cacheWrite"] = cache_write
    if cost is not None:
        usage["cost"] = {"total": cost}
    return {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "content": content,
            "provider": "ollama",
            "model": "qwen3.6:27b-mlx",
            "usage": usage,
            "stopReason": stop,
        },
    }


def test_the_reply_is_the_text_the_model_addressed_to_the_caller():
    result = PiAdapter.parse(stream(assistant(text="the answer")))

    assert result.ok
    assert result.text == "the answer"


def test_thinking_and_tool_calls_are_not_the_reply():
    """A model that thinks out loud puts most of the transcript in blocks the caller was
    never shown, and a grader reading those grades the working rather than the answer."""
    result = PiAdapter.parse(
        stream(
            assistant(thinking="let me consider", tool="read", stop="toolUse"),
            assistant(text="the answer"),
        )
    )

    assert result.text == "the answer"
    assert "consider" not in result.text


def test_input_tokens_include_cached_reads_and_writes():
    """pi's ``Usage`` also carries ``cacheRead`` and ``cacheWrite`` alongside ``input``.
    A skill's whole cost is cached input, so reading ``input`` alone would report no
    cost difference between the arms, which is the one number the benchmark exists to
    produce."""
    result = PiAdapter.parse(
        stream(assistant(inp=100, out=20, cache_read=8000, cache_write=500))
    )

    assert result.input_tokens == 100 + 8000 + 500


def test_usage_is_summed_across_turns():
    """Usage arrives per assistant message. Reading only the last one reports the final
    turn's cost as the run's, which understates every multi-turn run."""
    result = PiAdapter.parse(
        stream(
            assistant(tool="read", stop="toolUse", inp=8000, out=50),
            assistant(text="done", inp=9000, out=200),
        )
    )

    assert result.input_tokens == 17000
    assert result.output_tokens == 250
    assert result.total_tokens == 17250


def test_a_run_that_never_addressed_the_caller_is_not_scoreable():
    """It ended on a tool call and said nothing. Scoring it would enter an empty answer
    into the benchmark as a considered one."""
    result = PiAdapter.parse(stream(assistant(tool="read", stop="toolUse")))

    assert not result.ok
    assert result.failure == "the run ended without addressing the caller"


def test_a_run_that_stops_after_a_tool_call_but_still_answered_counts():
    """``toolUse`` is how a turn ends when the model calls a tool, not a sign the run
    was cut short -- the same reading Claude Code's own ``tool_use`` gets."""
    result = PiAdapter.parse(stream(assistant(text="done", tool="read", stop="toolUse")))

    assert result.ok


def test_a_run_truncated_by_length_is_a_failure_even_with_partial_text():
    """The treated arm carries the staging prefix and the turn spent reading
    SKILL.md, so it is the longer run and the one that hits a token ceiling first: a
    truncated treated answer must not score as a considered one."""
    result = PiAdapter.parse(stream(assistant(text="the answer trails off mid-", stop="length")))

    assert not result.ok
    assert result.failure == "stopped early: length"


def test_an_empty_stream_is_a_failure_and_keeps_the_output_for_diagnosis():
    result = PiAdapter.parse("not json at all\n", exit_code=1, stderr="boom")

    assert not result.ok
    assert result.failure == "exit 1"
    assert result.diagnostics == "not json at all\n"
    assert result.stderr == "boom"


def test_a_local_model_reports_no_cost_rather_than_a_cost_of_zero():
    """Zero reads as a measurement. A results file should not claim a free run was priced."""
    assert PiAdapter.parse(stream(assistant(text="hi"))).cost_usd is None
    assert PiAdapter.parse(stream(assistant(text="hi", cost=0.0))).cost_usd is None
    assert PiAdapter.parse(stream(assistant(text="hi", cost=0.25))).cost_usd == 0.25


def test_the_model_is_recorded_with_its_provider():
    """`qwen3.6:27b-mlx` alone does not say where it ran, and the same name served by
    ollama and by a hosted provider is not the same measurement."""
    result = PiAdapter.parse(stream(assistant(text="hi")))

    assert result.model == "qwen3.6:27b-mlx"
    assert result.model_canonical == "ollama/qwen3.6:27b-mlx"


def test_every_run_turns_off_everything_pi_would_otherwise_discover(tmp_path):
    """The measured leak: an un-isolated six-word probe drew 8,562 input tokens and the
    model reasoned about material no prompt had supplied. Ambient context reaches both
    arms, which survives a delta and ruins the reading of one."""
    argv = PiAdapter().argv(RunSpec(prompt="p", cwd=tmp_path, model="ollama/x"), SESSION_ID)

    for flag in ISOLATION:
        assert flag in argv


def test_every_run_is_denied_the_shell(tmp_path):
    """pi has no permission model: its own docs say built-in tools run shell commands
    with the permissions of the pi process. --exclude-tools bash is the only flag pi
    offers that denies a tool outright, so it stands in for the sandboxing pi does not
    have -- closing both a safety hole and a channel to the target skill's
    <skill>-workspace/ and the manifest.json that names which run holds which arm."""
    argv = PiAdapter().argv(RunSpec(prompt="p", cwd=tmp_path, model="ollama/x"), SESSION_ID)

    for token in DENY_SHELL:
        assert token in argv


def test_every_run_can_list_and_search_without_a_shell(tmp_path):
    """Measured on pi 1.5.2: with bash denied and only pi's default tools left, a run
    that had to map an unseen codebase could open a file only at a path it guessed.
    The + form adds to the defaults, so read, edit and write stay and bash stays
    excluded."""
    argv = PiAdapter().argv(RunSpec(prompt="p", cwd=tmp_path, model="ollama/x"), SESSION_ID)

    tools = argv[argv.index(LIST_TOOLS[0]) + 1]
    assert set(tools.split(",")) == {"+grep", "+find", "+ls"}
    for token in DENY_SHELL:
        assert token in argv


def test_every_run_is_pinned_to_the_session_its_result_names(tmp_path):
    """The session is where the run's tool calls are read from after the manifest, so
    the ID in the result has to be the one pi was given (#69)."""
    adapter = stub_binary(tmp_path)

    result = adapter.run(RunSpec(prompt="p", cwd=tmp_path, model="ollama/x"))

    argv = (tmp_path / "argv.txt").read_text().splitlines()
    assert argv[argv.index("--session-id") + 1] == result.session_id
    assert "--no-session" not in argv


def test_tool_calls_stay_out_of_the_reply_the_judge_reads():
    """Recorded on pi 1.5.2: the run listed two directories and read a file before it
    answered. The reply is the answer alone, so the judge input does not change (#69)."""
    result = PiAdapter.parse((FIXTURES / "tool_calls_stream.jsonl").read_text())

    assert result.ok
    assert result.text == "The word is **heron**."


def test_the_session_names_every_path_the_run_listed_and_read():
    calls = session_tool_calls(FIXTURES / "tool_calls_session.jsonl")

    assert calls == [
        {"tool": "ls", "path": "."},
        {"tool": "ls", "path": "sub"},
        {"tool": "read", "path": "sub/note.txt"},
    ]


def test_a_search_keeps_its_pattern_as_well_as_its_path(tmp_path):
    """A run that searched for manifest.json from its cwd shows ``.`` as the path; the
    pattern is what names the file it was looking for."""
    session = tmp_path / "session.jsonl"
    session.write_text(stream(
        {"type": "session", "id": "s"},
        {"type": "message", "message": {"role": "assistant", "content": [
            {"type": "thinking", "thinking": "look for it"},
            {"type": "toolCall", "id": "1", "name": "find",
             "arguments": {"pattern": "**/manifest.json", "path": ".", "limit": 5}},
            {"type": "toolCall", "id": "2", "name": "grep",
             "arguments": {"pattern": "with_skill", "glob": "*.json"}},
        ]}},
    ))

    assert session_tool_calls(session) == [
        {"tool": "find", "path": ".", "pattern": "**/manifest.json"},
        {"tool": "grep", "pattern": "with_skill", "glob": "*.json"},
    ]


def test_tool_calls_are_read_from_the_session_pi_saved_under_home(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    saved = tmp_path / SESSIONS / "--tmp-pi-probe--"
    saved.mkdir(parents=True)
    shutil.copy(
        FIXTURES / "tool_calls_session.jsonl",
        saved / f"2026-11-27T00-51-36-213Z_{SESSION_ID}.jsonl",
    )

    assert [call["tool"] for call in PiAdapter().tool_calls(SESSION_ID)] == ["ls", "ls", "read"]
    assert PiAdapter().tool_calls("not-a-session") is None


def test_every_run_names_its_thinking_level_rather_than_inheriting_one(tmp_path):
    """Without the flag a run takes ``defaultThinkingLevel`` from the operator's pi
    settings, and two results measured at different levels compare as equal (#67)."""
    argv = PiAdapter().argv(RunSpec(prompt="p", cwd=tmp_path, model="ollama/x"), SESSION_ID)

    assert argv[argv.index("--thinking") + 1] == "minimal"


def test_the_prompt_reaches_pi_through_stdin_not_argv(tmp_path):
    """Probed against the real binary: `pi -p "@/missing.md say hi" --mode json` exits
    1 trying to expand a file that is not there, and `pi -p "--not-a-flag hello"` exits
    1 as an unknown option. Only the treated arm's prompt carries the staging prefix,
    so a case prompt starting with `@` or `-` would be expanded or rejected in the
    baseline arm alone -- an arm asymmetry created by the case text rather than by the
    skill. Reading the prompt from stdin means pi never tokenises it as anything but
    text, in either arm."""
    dangerous = "@/missing-xyz.md say hi"
    adapter = stub_binary(tmp_path)

    result = adapter.run(RunSpec(prompt=dangerous, cwd=tmp_path, model="ollama/x"))

    argv = (tmp_path / "argv.txt").read_text()
    piped = (tmp_path / "stdin.txt").read_text()
    assert dangerous not in argv
    assert piped == dangerous
    assert result.ok


def test_the_bundle_is_staged_in_the_prompt_because_the_flag_stages_nothing(tmp_path):
    """Measured on pi 0.84.1: a bundle passed through `--skill` changed the prompt by zero
    tokens, and `--skill /nonexistent` exited zero in silence. pi's skills are
    progressively disclosed and its own docs warn models do not always reach for one, so
    the treated arm is told where the skill is and to read it."""
    bundle = tmp_path / "skills" / "target"
    bundle.mkdir(parents=True)
    adapter = PiAdapter()

    treated = adapter.compose(
        RunSpec(prompt="the case", cwd=tmp_path, model="ollama/x", skill_dir=bundle)
    )
    baseline = adapter.compose(RunSpec(prompt="the case", cwd=tmp_path, model="ollama/x"))

    assert str(bundle) in treated
    assert "SKILL.md" in treated
    assert treated.endswith("the case")
    assert baseline == "the case"
    assert "--skill" not in adapter.argv(
        RunSpec(prompt="the case", cwd=tmp_path, model="ollama/x", skill_dir=bundle), SESSION_ID
    )


def test_the_staging_line_never_tells_the_run_it_is_being_measured(tmp_path):
    """Only one arm carries the line, so anything it says about evaluation is said to one
    arm alone, and a run that knows it is watched is not the run the benchmark is about."""
    bundle = tmp_path / "skills" / "target"
    bundle.mkdir(parents=True)

    staged = PiAdapter().compose(
        RunSpec(prompt="the case", cwd=tmp_path, model="ollama/x", skill_dir=bundle)
    ).lower()

    for word in ("eval", "benchmark", "measur", "baseline", "arm", "compar", "with_skill"):
        assert word not in staged.replace(str(bundle).lower(), "")


def test_the_sandbox_string_names_the_flags_it_claims():
    """Provenance is where a reader decides what a number was measured under, so the
    claim has to be checkable against the argv rather than taken on trust."""
    sandbox = PiAdapter().sandbox

    for flag in ISOLATION:
        assert flag.removeprefix("--") in sandbox
    assert " ".join(THINKING) in sandbox


def test_staging_check_flags_a_probe_run_that_never_came_back(monkeypatch):
    """The guard standing between the harness and a silently-unstaged run has to be
    pinned itself: a bare or a staged probe that fails outright must not read as
    staging having worked."""
    monkeypatch.setattr(PiAdapter, "run", lambda self, spec: RunResult(failure="boom"))

    check = PiAdapter()._staging_check("ollama/x")

    assert not check.ok
    assert check.name == "skill staging"
    assert "did not come back" in check.detail


def test_staging_check_flags_a_bundle_that_reached_nothing(monkeypatch):
    """An adapter that stages nothing does not fail outright: it runs both arms
    identically and reports a delta of zero, indistinguishable from a worthless
    skill. Equal token counts between the bare and staged probes is exactly that
    state, and the check has to fail loudly rather than pass quietly."""
    monkeypatch.setattr(PiAdapter, "run", lambda self, spec: RunResult(input_tokens=100))

    check = PiAdapter()._staging_check("ollama/x")

    assert not check.ok
    assert "did not reach the run" in check.detail


def test_staging_check_reports_the_added_tokens_when_it_worked(monkeypatch):
    def fake_run(self, spec):
        tokens = 500 if spec.skill_dir is not None else 100
        return RunResult(input_tokens=tokens)

    monkeypatch.setattr(PiAdapter, "run", fake_run)

    check = PiAdapter()._staging_check("ollama/x")

    assert check.ok
    assert "400" in check.detail


def test_pi_is_reachable_through_the_registry_and_has_no_bare_mode():
    """`--bare` is a Claude Code trade: it drops OAuth for an API key. pi isolates by
    default, so asking for bare mode there is a request the adapter cannot honour."""
    assert isinstance(get("pi"), PiAdapter)

    with pytest.raises(AdapterError, match="pi has no bare mode"):
        get("pi", bare=True)


def test_runner_settings_are_refused_rather_than_ignored(tmp_path):
    adapter = stub_binary(tmp_path)
    spec = RunSpec(prompt="p", cwd=tmp_path, model="m", settings=tmp_path / "s.json")
    with pytest.raises(AdapterError, match="cannot honour runner_settings"):
        adapter.run(spec)
    assert not (tmp_path / "argv.txt").exists()
