import pytest

from skill_eval.adapters import (
    ADAPTERS,
    BASE_ENV,
    AdapterError,
    Health,
    RunResult,
    RunSpec,
    allowlisted_env,
    get,
)
from skill_eval.adapters.fake import Canned, FakeAdapter


def spec(tmp_path, **kwargs):
    kwargs.setdefault("prompt", "format the note")
    kwargs.setdefault("model", "test-model")
    return RunSpec(cwd=tmp_path, **kwargs)


def stage_skill(tmp_path, body="# formatter\nAlways use two spaces.\n"):
    skill_root = tmp_path / "skill"
    skill_dir = skill_root / "skills" / "example-formatter"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(body, encoding="utf-8")
    return skill_root, skill_dir


def test_a_run_without_a_model_is_refused(tmp_path):
    with pytest.raises(AdapterError, match="explicit model"):
        RunSpec(prompt="p", cwd=tmp_path, model="")


def test_the_environment_is_allowlisted_not_inherited():
    source = {
        "PATH": "/usr/bin",
        "HOME": "/home/someone",
        "GITHUB_TOKEN": "ghp_secret",
        "AWS_SECRET_ACCESS_KEY": "secret",
        "ANTHROPIC_API_KEY": "sk-ant",
        "CLAUDE_CODE_USE_BEDROCK": "1",
        "HTTPS_PROXY": "http://proxy:8080",
    }
    kept = allowlisted_env(("HTTPS_PROXY",), ("ANTHROPIC_", "CLAUDE_CODE_"), source=source)
    assert set(kept) == {
        "PATH",
        "HOME",
        "ANTHROPIC_API_KEY",
        "CLAUDE_CODE_USE_BEDROCK",
        "HTTPS_PROXY",
    }


def test_an_adapter_that_declares_nothing_still_starts():
    source = {"PATH": "/usr/bin", "GITHUB_TOKEN": "ghp_secret"}
    assert allowlisted_env(source=source) == {"PATH": "/usr/bin"}
    assert "PATH" in BASE_ENV


def test_unknown_adapters_name_the_known_ones():
    with pytest.raises(AdapterError, match="claude_code"):
        get("gemini_cli")


def test_the_registry_builds_both_adapters():
    assert get("fake").name == "fake"
    assert get("claude_code").name == "claude_code"


def test_total_tokens_sums_both_directions():
    result = RunResult(input_tokens=24358, output_tokens=4)
    assert result.total_tokens == 24362
    assert result.timing()["total_tokens"] == 24362


def test_timing_carries_the_failure(tmp_path):
    timing = RunResult(failure="timed out after 900s").timing()
    assert timing["failure"] == "timed out after 900s"
    assert timing["duration_ms"] == 0


def test_health_is_ok_only_when_every_check_is():
    from skill_eval.adapters import Check

    assert Health("fake", [Check("binary", True, "found")]).ok
    assert not Health("fake", [Check("binary", True, "found"), Check("auth", False, "no")]).ok


def test_the_fake_replays_a_canned_reply(tmp_path):
    adapter = FakeAdapter({"format the note": Canned(text="formatted", duration_ms=42)})
    result = adapter.run(spec(tmp_path))
    assert result.ok
    assert result.text == "formatted"
    assert result.duration_ms == 42
    assert adapter.calls[0].model == "test-model"


def test_an_unknown_prompt_fails_rather_than_scoring_nothing(tmp_path):
    result = FakeAdapter().run(spec(tmp_path))
    assert not result.ok
    assert "no canned response" in result.failure


def test_the_staged_skill_reaches_the_reply(tmp_path):
    adapter = FakeAdapter({"format the note": Canned(text="answer: {skill}")})
    skill_root, skill_dir = stage_skill(tmp_path)

    without = adapter.run(spec(tmp_path))
    with_skill = adapter.run(spec(tmp_path, skill_dir=skill_dir, skill_root=skill_root))

    assert without.text == "answer: "
    assert "two spaces" in with_skill.text
    assert with_skill.input_tokens > without.input_tokens


def test_the_fake_writes_the_files_a_case_expects(tmp_path):
    (tmp_path / "outputs").mkdir()
    adapter = FakeAdapter({"format the note": Canned(files={"report.md": "# report\n"})})
    adapter.run(spec(tmp_path))
    assert (tmp_path / "outputs" / "report.md").read_text() == "# report\n"


@pytest.mark.parametrize(
    ("mode", "expected"),
    [("fail", "exit 1"), ("timeout", "timed out")],
)
def test_the_degraded_modes_are_reachable(tmp_path, mode, expected):
    adapter = FakeAdapter({"format the note": Canned(text="x", mode=mode)})
    result = adapter.run(spec(tmp_path, timeout_seconds=30))
    assert not result.ok
    assert expected in result.failure


def test_a_denied_run_records_the_denial_and_leaves_the_verdict_to_the_runner(tmp_path):
    """The adapter cannot tell a run that was stopped from one that was refused a tool
    and delivered anyway; only the caller knows what the case asked for."""
    adapter = FakeAdapter({"format the note": Canned(text="x", mode="denied")})
    result = adapter.run(spec(tmp_path))
    assert result.permission_denials
    assert result.timing()["permission_denials"] == ["Write"]
    assert result.failure is None


def test_timing_carries_what_would_explain_a_failure():
    timing = RunResult(
        stderr="Credit balance is too low", stop_reason="max_tokens", exit_code=3, num_turns=4
    ).timing()
    assert timing["stderr"] == "Credit balance is too low"
    assert timing["stop_reason"] == "max_tokens"
    assert timing["exit_code"] == 3
    assert timing["num_turns"] == 4


def test_a_timed_out_run_reports_no_duration_rather_than_the_timeout(tmp_path):
    adapter = FakeAdapter({"format the note": Canned(mode="timeout")})
    result = adapter.run(spec(tmp_path, timeout_seconds=900))
    assert result.duration_ms == 0, "the timeout is a setting, not a measurement"
    assert result.total_tokens == 0


def test_every_adapter_names_how_it_confines_a_run():
    """It goes into the provenance block, where a reader has to be able to tell what
    the number was measured under."""
    for name in ADAPTERS:
        adapter = get(name)
        assert isinstance(adapter.sandbox, str) and adapter.sandbox
        assert callable(adapter.version)


def test_the_fake_reports_a_version_that_is_not_a_runtime():
    assert get("fake").version() == "fake"


def test_bare_is_refused_before_construction_when_the_adapter_has_no_bare_mode():
    with pytest.raises(AdapterError, match="fake has no bare mode"):
        get("fake", bare=True)


def test_a_genuine_constructor_typeerror_is_not_reported_as_a_missing_bare_mode():
    with pytest.raises(TypeError):
        get("fake", bogus=True)


def test_the_claude_code_adapter_declares_its_bare_mode():
    from skill_eval.adapters.claude_code import ClaudeCodeAdapter

    assert ClaudeCodeAdapter.supports_bare
