import json
import re
from pathlib import Path

import pytest

from skill_eval import __version__
from skill_eval.cli import build_parser

FIXTURES = Path(__file__).parent / "fixtures"

FIXTURE_NAMES = [
    "claude_p_escape_denied_acceptedits.json",
    "claude_p_escape_succeeded_allowedtools.json",
    "claude_p_plugin_dir_absent.json",
    "claude_p_plugin_dir_skill_loaded.json",
    "claude_p_response.json",
    "claude_p_write_allowed.json",
    "claude_p_write_denied.json",
]


def load(name):
    return json.loads((FIXTURES / name).read_text())


def test_version_is_exposed():
    assert __version__


def test_parser_builds():
    assert build_parser().prog == "skill-eval"


def test_fixture_set_is_complete():
    assert sorted(p.name for p in FIXTURES.glob("*.json")) == FIXTURE_NAMES


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_capture_describes_its_own_invocation(name):
    capture = load(name)
    for field in ("argv", "prompt", "cwd", "exit_code", "files_on_disk_after", "response"):
        assert field in capture, f"{name} is missing {field}"
    assert capture["argv"][0] == "claude"
    assert capture["cwd"].startswith("/tmp/spike")


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_response_is_a_result_envelope(name):
    response = load(name)["response"]
    assert response["type"] == "result"
    for field in (
        "result",
        "duration_ms",
        "usage",
        "modelUsage",
        "permission_denials",
        "total_cost_usd",
        "is_error",
    ):
        assert field in response, f"{name} is missing response.{field}"


@pytest.mark.parametrize("name", FIXTURE_NAMES)
def test_capture_leaks_no_local_environment(name):
    """Captures come from a real machine; the only paths that may survive are the neutral ones."""
    raw = (FIXTURES / name).read_text()
    for marker in ("/Users/", "/home/", "/private/", "CloudStorage", "OneDrive", "Vault"):
        assert marker not in raw, f"{name} leaks {marker}"
    for match in re.findall(r'"(/[^"]*)"', raw):
        assert match.startswith("/tmp/spike"), f"{name} leaks the absolute path {match}"
