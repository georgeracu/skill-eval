"""The plugin manifests and the operator prose.

The prose is the half of this tool a model reads at runtime, so the checks here are
the ones a reader cannot make: that the commands it names exist, that the files it
links to exist, and that nothing in what gets published names the machine it was
written on.
"""

import argparse
import json
import re
from pathlib import Path

import pytest

from skill_eval import __version__
from skill_eval.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / ".claude-plugin" / "plugin.json"
MARKETPLACE = ROOT / ".claude-plugin" / "marketplace.json"
SKILL_DIR = ROOT / "skills" / "skill-eval"
COMPANIONS = ("SKILL.md", "WORKFLOW.md", "REFERENCE.md", "BEST_PRACTICES.md")

PUBLISHED = [
    *SKILL_DIR.glob("*.md"),
    PLUGIN,
    MARKETPLACE,
    ROOT / "README.md",
    ROOT / "CHANGELOG.md",
    *(ROOT / "docs").glob("*.md"),
]

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
BASH_FENCE = re.compile(r"```bash\n(.*?)```", re.DOTALL)
INLINE_CODE = re.compile(r"`([^`\n]+)`")
COMMAND = re.compile(r"\Askill-eval ([a-z]+)")
LINK = re.compile(r"\]\((?!https?:)([^)#]+)")


def manifest(path):
    return json.loads(path.read_text(encoding="utf-8"))


def commands_named(name):
    """The verbs the prose tells a reader to run.

    Read from code spans and bash blocks only, because the heading of every one of
    these files starts with the harness's own name."""
    text = (SKILL_DIR / name).read_text(encoding="utf-8")
    spans = INLINE_CODE.findall(text)
    for block in BASH_FENCE.findall(text):
        spans += block.splitlines()
    return {match.group(1) for span in spans if (match := COMMAND.match(span.strip()))}


def cli_verbs():
    action = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return set(action.choices)


def test_the_plugin_manifest_carries_what_the_marketplace_shows():
    plugin = manifest(PLUGIN)
    assert plugin["name"] == "skill-eval"
    for field in ("description", "version", "author", "homepage", "repository", "license"):
        assert plugin.get(field), f"plugin.json has no {field}"


def test_the_plugin_version_tracks_the_harness_version():
    """A release that bumps one and not the other publishes a plugin claiming to be a
    version of the harness it does not ship."""
    assert manifest(PLUGIN)["version"].replace("-dev.", ".dev") == __version__


def test_the_marketplace_offers_this_repository_as_its_one_plugin():
    market = manifest(MARKETPLACE)
    assert market["name"] and market["owner"]["name"]
    entries = market["plugins"]
    assert len(entries) == 1
    assert entries[0]["name"] == manifest(PLUGIN)["name"]
    assert entries[0]["source"] == "."


def test_the_skill_declares_no_allowed_tools():
    """Naming a tool there pre-approves every invocation of it, path check included --
    measured in the runtime, and this skill works inside somebody else's source tree."""
    body = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    assert "allowed-tools" not in FRONTMATTER.match(body).group(1)


def test_the_skill_is_named_for_the_directory_it_ships_in():
    front = FRONTMATTER.match((SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")).group(1)
    assert re.search(r"^name: (\S+)", front, re.MULTILINE).group(1) == SKILL_DIR.name
    assert "description:" in front


@pytest.mark.parametrize("name", COMPANIONS)
def test_every_command_the_prose_names_exists(name):
    assert commands_named(name) <= cli_verbs(), f"{name} names a command the CLI does not have"


def test_every_command_the_cli_has_is_documented():
    documented = set().union(*(commands_named(name) for name in COMPANIONS))
    assert cli_verbs() <= documented, "the CLI has a verb the operator prose never mentions"


@pytest.mark.parametrize("name", COMPANIONS)
def test_every_link_the_prose_makes_resolves(name):
    for target in LINK.findall((SKILL_DIR / name).read_text(encoding="utf-8")):
        assert (SKILL_DIR / target.strip()).exists(), f"{name} links to a missing {target}"


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda p: p.name)
def test_published_files_carry_no_local_environment(path):
    """This repository is public under a personal identity. A path from the machine it
    was written on would disclose the machine and the employer permanently."""
    raw = path.read_text(encoding="utf-8")
    for marker in ("/Users/", "/home/", "CloudStorage", "OneDrive"):
        assert marker not in raw, f"{path.name} leaks {marker}"
