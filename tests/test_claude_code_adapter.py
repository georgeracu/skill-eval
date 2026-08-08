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
from skill_eval.adapters.claude_code import ClaudeCodeAdapter

FIXTURES = Path(__file__).parent / "fixtures"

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


def test_a_denied_run_is_a_failure_however_cheerful_the_envelope():
    payload = load("claude_p_write_denied.json")
    assert payload["subtype"] == "success" and payload["is_error"] is False
    result = ClaudeCodeAdapter.parse(payload, exit_code=0)
    assert not result.ok
    assert result.failure == "permission denied: Write"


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


def test_output_that_is_not_json_is_a_failure_with_the_text_kept(tmp_path):
    (tmp_path / "response.json").write_text("not json at all", encoding="utf-8")
    result = stub_binary(tmp_path).run(spec(tmp_path))
    assert not result.ok
    assert "not JSON" in result.failure
    assert result.text == "not json at all"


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
