"""How the staged bundle reaches the run, pinned to the capture pair that shows it.

The with-skill arm is only meaningful if the skill actually arrives. These two
captures are the same prompt, model and permission mode, differing only in
``--plugin-dir``: the skill's literal token reaches the transcript in one and
appears nowhere in the other.
"""

import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.findings

FIXTURES = Path(__file__).parent / "fixtures"
TOKEN = "ZX-COMPLIANT-77"


def load(name):
    return json.loads((FIXTURES / name).read_text())


def test_a_plugin_directory_puts_the_skill_in_front_of_the_run():
    capture = load("claude_p_plugin_dir_skill_loaded.json")
    assert "--plugin-dir" in capture["argv"]
    assert TOKEN in capture["response"]["result"]


def test_the_baseline_arm_sees_no_trace_of_it():
    capture = load("claude_p_plugin_dir_absent.json")
    assert "--plugin-dir" not in capture["argv"]
    assert TOKEN not in capture["response"]["result"]
    assert "status-line-formatter" not in capture["response"]["result"]


def test_the_pair_differs_only_in_the_exposure():
    loaded = load("claude_p_plugin_dir_skill_loaded.json")
    absent = load("claude_p_plugin_dir_absent.json")
    assert loaded["prompt"] == absent["prompt"]
    assert loaded["cwd"] == absent["cwd"]
    for flag in ("--model", "--permission-mode"):
        assert loaded["argv"][loaded["argv"].index(flag) + 1] == absent["argv"][
            absent["argv"].index(flag) + 1
        ]


def test_neither_arm_was_denied_a_tool():
    for name in ("claude_p_plugin_dir_skill_loaded.json", "claude_p_plugin_dir_absent.json"):
        assert load(name)["response"]["permission_denials"] == []
