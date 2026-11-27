"""The Claude Code adapter, exercised against captures and against a stub binary.

The captures are real responses; replaying them means a change in the runtime's
output shape fails here rather than surfacing as a zero in a benchmark. The stub
covers what a capture cannot: the argv the harness builds, the environment the
child is handed, and what happens when the runtime never answers.
"""

import json
import os
from pathlib import Path

import pytest

from skill_eval.adapters import AdapterError, RunSpec
from skill_eval.adapters.claude_code import ClaudeCodeAdapter, session_activated

FIXTURES = Path(__file__).parent / "fixtures"
SESSIONS = FIXTURES / "sessions"

STUB = """#!/bin/sh
case "$1" in
  --version) echo "9.9.9 (Claude Code)" ;;
  auth)
    echo '{"loggedIn":true,"authMethod":"claude.ai","email":"someone@example.com",'
    echo '"orgName":"Example Org","orgId":"abc"}'
    ;;
  *)
    printf '%s\\n' "$@" > "$PWD/argv.txt"
    env > "$PWD/env.txt"
    if [ -f "$PWD/sleep" ]; then sleep 5; fi
    cat "$PWD/response.json"
    ;;
esac
"""


def load(name):
    return json.loads((FIXTURES / name).read_text())["response"]


def stub_binary(tmp_path):
    path = tmp_path / "claude-stub"
    path.write_text(STUB, encoding="utf-8")
    path.chmod(0o755)
    return ClaudeCodeAdapter(binary=str(path))


def spec(tmp_path, **kwargs):
    kwargs.setdefault("prompt", "format the note")
    kwargs.setdefault("model", "sonnet")
    return RunSpec(cwd=tmp_path, **kwargs)


def stage_skill(tmp_path):
    skill_root = tmp_path / "skill"
    skill_dir = skill_root / "skills" / "example-formatter"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("# formatter\n", encoding="utf-8")
    return skill_root, skill_dir


def test_input_tokens_sum_the_three_fields():
    result = ClaudeCodeAdapter.parse(load("claude_p_response.json"))
    assert result.input_tokens == 2 + 15743 + 8613
    assert result.output_tokens == 4
    assert result.ok


def test_the_resolved_model_is_recorded_over_the_canonical_one():
    result = ClaudeCodeAdapter.parse(load("claude_p_response.json"))
    assert result.model == "claude-opus-5[1m]"
    assert result.model_canonical == "claude-opus-5"


def test_a_denial_survives_a_cheerful_envelope():
    """The envelope calls it a success and the run wrote nothing. The denial is what
    carries that, so it is recorded rather than folded into the failure field, where
    the runner reads it against what the case asked for."""
    payload = load("claude_p_write_denied.json")
    assert payload["subtype"] == "success" and payload["is_error"] is False
    result = ClaudeCodeAdapter.parse(payload, exit_code=0)
    assert result.denied_tools == ["Write"]
    assert result.failure is None


def test_a_non_zero_exit_outranks_the_envelope():
    result = ClaudeCodeAdapter.parse(load("claude_p_response.json"), exit_code=2)
    assert result.failure == "exit 2"


def test_an_error_envelope_names_its_subtype():
    result = ClaudeCodeAdapter.parse({"is_error": True, "subtype": "error_max_turns"})
    assert result.failure == "runtime error: error_max_turns"


def test_a_missing_usage_block_reads_as_zero_not_a_crash():
    result = ClaudeCodeAdapter.parse({"result": "hi"})
    assert result.total_tokens == 0
    assert result.text == "hi"


def test_the_argv_passes_the_model_and_never_pre_approves_write(tmp_path):
    argv = ClaudeCodeAdapter().argv(spec(tmp_path))
    assert argv[1:3] == ["-p", "format the note"]
    assert "--model" in argv and "sonnet" in argv
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"
    assert "--allowedTools" not in argv


def test_the_staged_bundle_is_offered_as_a_plugin_directory(tmp_path):
    skill_root, skill_dir = stage_skill(tmp_path)
    argv = ClaudeCodeAdapter().argv(spec(tmp_path, skill_dir=skill_dir, skill_root=skill_root))
    assert argv[argv.index("--plugin-dir") + 1] == str(skill_root)


def test_the_plugin_manifest_lands_beside_the_bundle_not_inside_it(tmp_path):
    cwd = tmp_path / "sandbox"
    cwd.mkdir()
    skill_root, skill_dir = stage_skill(tmp_path)
    (cwd / "response.json").write_text(json.dumps(load("claude_p_response.json")), encoding="utf-8")

    stub_binary(tmp_path).run(spec(cwd, skill_dir=skill_dir, skill_root=skill_root))

    raw = (skill_root / ".claude-plugin" / "plugin.json").read_text()
    assert json.loads(raw)["name"] == "example-formatter"
    assert not (skill_dir / ".claude-plugin").exists()


def test_the_manifest_tells_the_run_nothing_about_being_measured(tmp_path):
    """Only one arm gets a manifest at all, so anything it says is asymmetric."""
    cwd = tmp_path / "sandbox"
    cwd.mkdir()
    skill_root, skill_dir = stage_skill(tmp_path)
    (cwd / "response.json").write_text(json.dumps(load("claude_p_response.json")), encoding="utf-8")

    stub_binary(tmp_path).run(spec(cwd, skill_dir=skill_dir, skill_root=skill_root))

    raw = (skill_root / ".claude-plugin" / "plugin.json").read_text().lower()
    for word in ("eval", "benchmark", "measur", "baseline", "with_skill", "compar", "test"):
        assert word not in raw


def test_a_bundle_staged_outside_a_collection_is_refused(tmp_path):
    skill_root = tmp_path / "skill"
    skill_dir = skill_root / "example-formatter"
    skill_dir.mkdir(parents=True)
    with pytest.raises(AdapterError, match="skills/<name>"):
        ClaudeCodeAdapter().run(spec(tmp_path, skill_dir=skill_dir, skill_root=skill_root))


def test_the_child_gets_an_allowlist_and_not_the_callers_secrets(tmp_path, monkeypatch):
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")
    monkeypatch.setenv("ANTHROPIC_BASE_URL", "https://example.invalid")
    (tmp_path / "response.json").write_text(json.dumps(load("claude_p_response.json")))

    stub_binary(tmp_path).run(spec(tmp_path))

    lines = (tmp_path / "env.txt").read_text().splitlines()
    passed = dict(line.split("=", 1) for line in lines if "=" in line)
    assert "GITHUB_TOKEN" not in passed
    assert passed["ANTHROPIC_BASE_URL"] == "https://example.invalid"
    assert passed["PATH"] == os.environ["PATH"]
    assert "USER" in passed, "the CLI reports itself logged out without it"


def test_a_run_that_never_answers_is_recorded_not_raised(tmp_path):
    (tmp_path / "sleep").write_text("", encoding="utf-8")
    (tmp_path / "response.json").write_text("{}", encoding="utf-8")

    result = stub_binary(tmp_path).run(spec(tmp_path, timeout_seconds=0.5))

    assert not result.ok
    assert result.failure == "timed out after 0.5s"


def test_runtime_output_never_becomes_the_answer(tmp_path):
    """Only the skill arms pass --plugin-dir, so runtime complaints about it are
    arm-correlated: in a graded file they are a configuration label."""
    (tmp_path / "response.json").write_text("error: unknown option --plugin-dir", encoding="utf-8")
    result = stub_binary(tmp_path).run(spec(tmp_path))
    assert not result.ok
    assert result.text == ""
    assert result.diagnostics == "error: unknown option --plugin-dir"


def test_a_missing_binary_is_a_configuration_error(tmp_path):
    with pytest.raises(AdapterError, match="doctor"):
        ClaudeCodeAdapter(binary=str(tmp_path / "absent")).run(spec(tmp_path))


def test_doctor_reads_whether_it_is_logged_in_and_nothing_about_who(tmp_path):
    health = stub_binary(tmp_path).check()
    rendered = json.dumps(health.as_dict())

    assert health.ok
    assert "logged in via claude.ai" in rendered
    for private in ("someone@example.com", "Example Org", "abc"):
        assert private not in rendered


def test_doctor_reports_the_version_it_found(tmp_path):
    checks = {check.name: check for check in stub_binary(tmp_path).check().checks}
    assert checks["version"].detail == "9.9.9 (Claude Code)"


def test_doctor_stops_at_the_missing_binary(tmp_path):
    health = ClaudeCodeAdapter(binary=str(tmp_path / "absent")).check()
    assert not health.ok
    assert [check.name for check in health.checks] == ["binary"]


def test_the_probe_confirms_the_fields_the_harness_reads(tmp_path, monkeypatch):
    """The probe runs in a temporary directory of its own, so the stub is pointed
    at a response through the working directory it is given."""
    captured = {}

    def fake_run(self, run_spec):
        captured["cwd"] = run_spec.cwd
        return ClaudeCodeAdapter.parse(load("claude_p_response.json"))

    monkeypatch.setattr(ClaudeCodeAdapter, "run", fake_run)
    checks = {check.name: check for check in stub_binary(tmp_path).check(model="haiku").checks}

    assert checks["structured output"].ok
    assert captured["cwd"] != tmp_path


def test_the_probe_names_the_fields_a_changed_runtime_stopped_sending(tmp_path, monkeypatch):
    monkeypatch.setattr(
        ClaudeCodeAdapter, "run", lambda self, run_spec: ClaudeCodeAdapter.parse({"result": "pong"})
    )
    checks = {check.name: check for check in stub_binary(tmp_path).check(model="haiku").checks}

    assert not checks["structured output"].ok
    assert "duration_ms" in checks["structured output"].detail


def test_a_non_zero_exit_with_no_envelope_reports_the_exit_and_keeps_stderr(tmp_path):
    """The operator otherwise learns 'response was not JSON' and never why."""
    stub = tmp_path / "broke"
    stub.write_text(
        '#!/bin/sh\necho "Credit balance is too low" >&2\nexit 3\n', encoding="utf-8"
    )
    stub.chmod(0o755)

    result = ClaudeCodeAdapter(binary=str(stub)).run(spec(tmp_path))

    assert result.failure == "exit 3"
    assert "Credit balance is too low" in result.stderr
    assert result.timing()["stderr"].strip() == "Credit balance is too low"


def test_a_run_that_stopped_short_of_its_answer_is_not_a_score():
    """Truncation is likelier in the arm carrying a skill, so scoring it biases the
    delta in the direction the harness is meant to measure."""
    result = ClaudeCodeAdapter.parse(
        {"result": "half an ans", "stop_reason": "max_tokens", "is_error": False}
    )
    assert result.failure == "stopped early: max_tokens"


def test_a_complete_run_with_no_stop_reason_is_still_a_score():
    assert ClaudeCodeAdapter.parse({"result": "done"}).ok
    assert ClaudeCodeAdapter.parse({"result": "done", "stop_reason": "end_turn"}).ok


def test_the_model_recorded_is_the_one_that_did_the_work():
    """A run can bill a small side model too, and provenance naming the wrong one
    makes the delta unreadable."""
    result = ClaudeCodeAdapter.parse({
        "result": "done",
        "modelUsage": {
            "claude-haiku-4-5": {"outputTokens": 12, "canonicalModel": "claude-haiku-4-5"},
            "claude-sonnet-5[1m]": {"outputTokens": 2400, "canonicalModel": "claude-sonnet-5"},
        },
    })
    assert result.model == "claude-sonnet-5[1m]"
    assert result.model_canonical == "claude-sonnet-5"


def test_an_envelope_of_the_wrong_shape_does_not_crash_the_run():
    result = ClaudeCodeAdapter.parse({"duration_ms": "26s", "usage": "none", "modelUsage": []})
    assert result.duration_ms == 0
    assert result.total_tokens == 0
    assert result.model is None


def test_the_allowlist_refuses_the_variables_that_rebind_the_model(tmp_path, monkeypatch):
    """--model exists so the runner model is not an environment artefact; letting
    ANTHROPIC_DEFAULT_SONNET_MODEL through puts it straight back."""
    for name in (
        "ANTHROPIC_MODEL",
        "ANTHROPIC_DEFAULT_SONNET_MODEL",
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS",
    ):
        monkeypatch.setenv(name, "something-else")
    monkeypatch.setenv("NODE_EXTRA_CA_CERTS", "/etc/ssl/corporate.pem")
    (tmp_path / "response.json").write_text(json.dumps(load("claude_p_response.json")))

    stub_binary(tmp_path).run(spec(tmp_path))

    lines = (tmp_path / "env.txt").read_text().splitlines()
    passed = dict(line.split("=", 1) for line in lines if "=" in line)
    for refused in (
        "ANTHROPIC_MODEL",
        "ANTHROPIC_DEFAULT_SONNET_MODEL",
        "CLAUDE_CODE_MAX_OUTPUT_TOKENS",
    ):
        assert refused not in passed
    assert passed["NODE_EXTRA_CA_CERTS"] == "/etc/ssl/corporate.pem"


def test_doctor_reports_the_binary_without_the_account_name(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: tmp_path))
    checks = {check.name: check for check in stub_binary(tmp_path).check().checks}
    assert checks["binary"].detail.startswith("~/")
    assert str(tmp_path) not in checks["binary"].detail


def test_doctor_does_not_echo_the_auth_method_back(tmp_path, monkeypatch):
    """The field is the runtime's to fill; an account name inside it would be
    printed verbatim by a check whose whole point is not to print one."""
    monkeypatch.setattr(
        ClaudeCodeAdapter,
        "_capture",
        lambda self, argv, timeout: type(
            "R",
            (),
            {
                "returncode": 0,
                "stdout": json.dumps(
                    {"loggedIn": True, "authMethod": "claude.ai (someone@example.com, Example Org)"}
                ),
            },
        )(),
    )
    check = ClaudeCodeAdapter()._auth_check()
    assert check.ok
    assert "someone@example.com" not in check.detail
    assert check.detail == "logged in via an unrecognised method"


def test_doctor_names_the_user_level_context_that_reaches_both_arms(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / ".claude" / "skills" / "devils-advocate").mkdir(parents=True)
    (home / ".claude" / "CLAUDE.md").write_text("standing instructions\n", encoding="utf-8")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))

    checks = {check.name: check for check in stub_binary(tmp_path).check().checks}

    assert "1 user skills" in checks["ambient context"].detail
    assert "user instruction files" in checks["ambient context"].detail


def test_bare_mode_isolates_the_run_and_says_what_it_costs(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_AUTH_TOKEN", raising=False)
    adapter = ClaudeCodeAdapter(binary=str(tmp_path / "claude-stub"), bare=True)

    assert "--bare" in adapter.argv(spec(tmp_path))

    stub = stub_binary(tmp_path)
    stub.bare = True
    checks = {check.name: check for check in stub.check().checks}
    assert not checks["authentication"].ok
    assert "no API key" in checks["authentication"].detail
    assert checks["ambient context"].detail == "isolated by --bare"

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")
    checks = {check.name: check for check in stub.check().checks}
    assert checks["authentication"].ok


def test_a_reply_schema_is_passed_to_the_runtime_as_compact_json(tmp_path):
    schema = {"type": "object", "properties": {"A": {"type": "object"}}, "required": ["A"]}
    argv = ClaudeCodeAdapter().argv(spec(tmp_path, json_schema=schema))
    assert argv[argv.index("--json-schema") + 1] == (
        '{"type":"object","properties":{"A":{"type":"object"}},"required":["A"]}'
    )


def test_no_schema_means_no_schema_flag(tmp_path):
    assert "--json-schema" not in ClaudeCodeAdapter().argv(spec(tmp_path))


def test_the_validated_object_is_the_text_when_the_envelope_carries_one():
    payload = {**load("claude_p_response.json"), "result": "ignored", "stop_reason": "tool_use"}
    payload["structured_output"] = {"A": {"passed": True}}
    result = ClaudeCodeAdapter.parse(payload)
    assert result.text == json.dumps({"A": {"passed": True}})
    assert result.failure is None


def test_the_result_is_the_text_when_the_envelope_has_no_structured_output():
    payload = load("claude_p_response.json")
    assert "structured_output" not in payload
    assert ClaudeCodeAdapter.parse(payload).text == payload["result"]


def test_runner_settings_are_passed_as_a_settings_file(tmp_path):
    settings = tmp_path / "runner-settings.json"
    argv = ClaudeCodeAdapter().argv(spec(tmp_path, settings=settings))
    assert argv[argv.index("--settings") + 1] == str(settings)
    assert argv[argv.index("--permission-mode") + 1] == "acceptEdits"


def test_no_settings_flag_without_runner_settings(tmp_path):
    assert "--settings" not in ClaudeCodeAdapter().argv(spec(tmp_path))


def test_every_run_is_pinned_to_a_session_it_records(tmp_path):
    (tmp_path / "response.json").write_text(json.dumps(load("claude_p_response.json")))

    result = stub_binary(tmp_path).run(spec(tmp_path))

    argv = (tmp_path / "argv.txt").read_text().splitlines()
    assert argv[argv.index("--session-id") + 1] == result.session_id
    assert result.timing()["session_id"] == result.session_id


def test_a_run_that_never_answers_still_names_its_session(tmp_path):
    (tmp_path / "sleep").write_text("", encoding="utf-8")
    (tmp_path / "response.json").write_text("{}", encoding="utf-8")

    result = stub_binary(tmp_path).run(spec(tmp_path, timeout_seconds=0.5))

    assert result.session_id


@pytest.mark.parametrize("fixture, skill, expected", [
    ("loaded_namespaced.jsonl", "spec-discovery", True),
    ("loaded_plain_name.jsonl", "spec-design-review", True),
    ("unknown_skill.jsonl", "spec-discovery", False),
    ("no_skill_call.jsonl", "spec-discovery", False),
    ("loaded_namespaced.jsonl", "spec-generator", False),
    ("calibration_names_the_skill.jsonl", "spec-discovery", False),
    ("calibration_names_the_skill_second.jsonl", "spec-discovery", False),
    ("calibration_names_the_skill_and_the_task.jsonl", "spec-discovery", True),
    ("calibration_unrelated.jsonl", "spec-discovery", False),
])
def test_activation_is_read_from_a_captured_session(fixture, skill, expected):
    """Captured from real runs and reduced to what detection reads (#44).

    The calibration captures went through ``--session-id``. Both runs whose prompt names
    only the skill stopped on a user-level instruction before calling it, which is the
    stop this check exists to make visible, so they read False. The prompt that also
    satisfies that instruction loads the skill and reads True."""
    assert session_activated(SESSIONS / fixture, skill) is expected


def write_session(path, *events):
    path.write_text("".join(json.dumps(event) + "\n" for event in events), encoding="utf-8")
    return path


CWD = "/tmp/real/skill-eval-abc123/sandbox"
STAGED = "/tmp/link/skill-eval-abc123/skill/skills/example-formatter"


def read_of(target, is_error=False):
    result = {"type": "tool_result", "tool_use_id": "r1", "content": "ok"}
    if is_error:
        result["is_error"] = True
    return (
        {"type": "assistant", "cwd": CWD, "message": {"role": "assistant", "content": [
            {"type": "tool_use", "id": "r1", "name": "Read", "input": {"file_path": target}},
        ]}},
        {"type": "user", "cwd": CWD, "message": {"role": "user", "content": [result]}},
    )


def test_a_read_of_the_staged_skill_file_counts_as_loading_it(tmp_path):
    session = write_session(tmp_path / "s.jsonl", *read_of(f"{STAGED}/SKILL.md"))
    assert session_activated(session, "example-formatter") is True


def test_a_read_that_failed_does_not(tmp_path):
    session = write_session(tmp_path / "s.jsonl", *read_of(f"{STAGED}/SKILL.md", is_error=True))
    assert session_activated(session, "example-formatter") is False


def test_a_reply_that_writes_the_base_directory_line_does_not(tmp_path):
    session = write_session(tmp_path / "s.jsonl", {
        "type": "assistant", "cwd": CWD, "message": {"role": "assistant", "content": [
            {"type": "text", "text": f"Base directory for this skill: {STAGED}"},
        ]},
    })
    assert session_activated(session, "example-formatter") is False


def test_a_skill_loaded_from_another_sandbox_does_not(tmp_path):
    other = STAGED.replace("abc123", "zzz999")
    session = write_session(tmp_path / "s.jsonl", {
        "type": "user", "isMeta": True, "cwd": CWD, "message": {"role": "user", "content": [
            {"type": "text", "text": f"Base directory for this skill: {other}"},
        ]},
    })
    assert session_activated(session, "example-formatter") is False


def test_a_session_with_no_working_directory_is_unknown(tmp_path):
    session = write_session(tmp_path / "s.jsonl", {"type": "summary"})
    assert session_activated(session, "example-formatter") is None


def test_the_session_is_found_under_home_by_its_id(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    project = tmp_path / ".claude" / "projects" / "-tmp-real-sandbox"
    project.mkdir(parents=True)
    (project / "abc.jsonl").write_bytes((SESSIONS / "loaded_namespaced.jsonl").read_bytes())

    adapter = ClaudeCodeAdapter()

    assert adapter.activated("abc", "spec-discovery") is True
    assert adapter.activated("missing", "spec-discovery") is None
