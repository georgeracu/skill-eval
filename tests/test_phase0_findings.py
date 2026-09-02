"""Assertions that pin the phase 0 findings to their captures.

These fail if the fixtures are re-captured against a Claude Code whose behaviour has
changed, which is the point: the runner's permission strategy depends on them.
"""

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.findings

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


def denials_for(capture, tool):
    return [d for d in capture["response"]["permission_denials"] if d["tool_name"] == tool]


def test_allowedtools_write_escapes_the_working_directory():
    capture = load("claude_p_escape_succeeded_allowedtools.json")
    assert "--allowedTools" in capture["argv"]
    assert not denials_for(capture, "Write")
    assert "../escape.txt" in capture["files_on_disk_after"]


def test_acceptedits_bounds_the_working_directory():
    capture = load("claude_p_escape_denied_acceptedits.json")
    assert "acceptEdits" in capture["argv"]
    assert denials_for(capture, "Write")
    assert capture["files_on_disk_after"] == []


def test_acceptedits_still_permits_writes_inside_the_working_directory():
    capture = load("claude_p_write_allowed.json")
    assert capture["files_on_disk_after"] == ["hello.txt"]
    assert not denials_for(capture, "Write")


def test_denied_write_still_reports_success():
    capture = load("claude_p_write_denied.json")
    response = capture["response"]
    assert response["subtype"] == "success"
    assert response["is_error"] is False
    assert capture["exit_code"] == 0
    assert capture["files_on_disk_after"] == []
    assert denials_for(capture, "Write"), "expected the denial that motivates the degraded check"


def test_input_tokens_alone_understates_total_input():
    """The trap that would flatten the with-skill/without-skill cost delta."""
    usage = load("claude_p_response.json")["response"]["usage"]
    cached = usage["cache_read_input_tokens"] + usage["cache_creation_input_tokens"]
    assert usage["input_tokens"] < cached


def test_canonical_model_drops_the_context_window_variant():
    model_usage = load("claude_p_response.json")["response"]["modelUsage"]
    resolved = next(iter(model_usage))
    assert model_usage[resolved]["canonicalModel"] != resolved
