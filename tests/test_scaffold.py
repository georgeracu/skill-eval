import json
import re
import subprocess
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


REPO = Path(__file__).resolve().parents[1]

HOME_MARKERS = (b"/Users/", b"/private/var/", b"CloudStorage", b"OneDrive")
"""Where the author's machine shows through. The employer name belongs on this list and
is deliberately not on it: writing it here would put it in the tree this test exists to
keep it out of. It is checked by eye, and the absence of a home directory path is what
makes that check small enough to do."""

DECLARES_THE_MARKERS = ("tests/test_scaffold.py", "tests/test_plugin.py")
"""The two files allowed to contain them, because they are the guards.

``test_plugin.py`` checks the same markers against ``PUBLISHED``, a list of the files that
ship in the plugin. This one takes whatever git would publish, which is the difference that
matters: a results file or a findings note nobody thought to add to that list is exactly the
kind of file a path leaks into."""


def tracked_files():
    """Every file git would publish. Not a filesystem walk: the workspace directories hold
    real sandbox paths from real runs, and they are ignored rather than absent.

    Read as bytes downstream, so nothing is exempted for failing to decode. A guard that
    skips what it cannot read is a guard that goes quiet exactly when a binary lands in the
    tree -- and image metadata and build artefacts are places an absolute path ends up
    without anyone typing it."""
    listed = subprocess.run(
        ["git", "ls-files", "-z"], cwd=REPO, capture_output=True, text=True, check=True
    )
    return [name for name in listed.stdout.split("\0") if name]


def test_the_tracked_tree_carries_no_path_from_the_machine_it_was_written_on():
    """The fixture check above covers seven recorded captures. Everything else that gets
    committed -- results files, findings, eval inputs, prose -- is written by a model or by
    hand on the same machine, and a leak in any of them ships just as far."""
    names = tracked_files()
    assert len(names) > 20, "git listed almost nothing; the guard would pass on an empty tree"

    for name in names:
        if name in DECLARES_THE_MARKERS:
            continue
        raw = (REPO / name).read_bytes()
        for marker in HOME_MARKERS:
            assert marker not in raw, f"{name} leaks {marker.decode()}"
