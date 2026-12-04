"""The plugin manifest and the operator prose.

The prose is the half of this tool a model reads at runtime, so a command or a flag
it names wrongly is a defect rather than a typo. The checks here are the ones a
reader cannot make: that every invocation the prose prints would parse, that the
flags a wrong answer depends on are still required, that the files it links to
exist, and that nothing published names the machine it was written on.
"""

import argparse
import importlib.metadata
import json
import os
import re
from pathlib import Path

import pytest

from skill_eval import __version__
from skill_eval.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
PLUGIN = ROOT / ".claude-plugin" / "plugin.json"
SKILL_DIR = ROOT / "skills" / "skill-eval"
ENTRY_POINT = ROOT / "bin" / "skill-eval"
COMPANIONS = ("SKILL.md", "WORKFLOW.md", "REFERENCE.md", "BEST_PRACTICES.md")

PUBLISHED = [
    *SKILL_DIR.glob("*.md"),
    PLUGIN,
    ROOT / "README.md",
    ROOT / "GUIDE.md",
    ROOT / "CHANGELOG.md",
    ROOT / "pyproject.toml",
    ENTRY_POINT,
    *(ROOT / "docs").glob("*.md"),
    *(ROOT / "src").rglob("*.py"),
    *(ROOT / "fixtures").rglob("*.md"),
    *(ROOT / "fixtures").rglob("*.json"),
]

REQUIRED_FLAGS = {
    ("iterate", "--model"),
    ("iterate", "--skill"),
    ("snapshot", "--skill"),
    ("feedback", "--skill"),
    ("feedback", "--iteration"),
}
"""Flags whose loss would not raise. Without ``--model`` a run inherits the ambient
one and the benchmark is a measurement of the environment."""

FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n", re.DOTALL)
BASH_FENCE = re.compile(r"```bash\n(.*?)```", re.DOTALL)
INLINE_CODE = re.compile(r"`([^`\n]+)`")
INVOCATION = re.compile(r"\Askill-eval ([a-z]+)(.*)", re.DOTALL)
PLACEHOLDER = re.compile(r"\A(<.*>|N)\Z")
LINK = re.compile(r"\]\((?!https?:)([^)]+)\)")
HEADING = re.compile(r"^#+ (.+)$", re.MULTILINE)


def manifest(path):
    return json.loads(path.read_text(encoding="utf-8"))


def invocations(name):
    """Every command the prose tells a reader to run, as (verb, flags).

    Read from code spans and bash blocks only, because the heading of every one of
    these files starts with the harness's own name.
    """
    text = (SKILL_DIR / name).read_text(encoding="utf-8")
    spans = INLINE_CODE.findall(text)
    for block in BASH_FENCE.findall(text):
        spans += block.replace("\\\n", " ").splitlines()
    found = []
    for span in spans:
        match = INVOCATION.match(span.split("#")[0].strip())
        if match:
            found.append((match.group(1), [_literal(word) for word in match.group(2).split()]))
    return found


def _literal(word):
    """One documented word as the shell would receive it: optional brackets dropped,
    an alternation reduced to its first branch, a placeholder given a value."""
    word = word.strip("[]").split("|")[0]
    return "1" if PLACEHOLDER.match(word) else word


def subparsers():
    action = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    return action.choices


def anchor(text):
    """A heading's fragment, the way the renderers make it: punctuation dropped,
    then whitespace hyphenated -- so an em dash leaves the double hyphen behind."""
    return re.sub(r"\s", "-", re.sub(r"[^\w\s-]", "", text.lower()).strip())


def test_the_plugin_manifest_is_complete():
    plugin = manifest(PLUGIN)
    assert plugin["name"] == "skill-eval"
    for field in ("description", "version", "author", "homepage", "repository", "license"):
        assert plugin.get(field), f"plugin.json has no {field}"


def test_one_version_reaches_the_manifest_the_package_and_the_command():
    """Three places state it; a release that bumps one publishes a plugin claiming to
    be a version of a harness it does not ship."""
    assert manifest(PLUGIN)["version"].replace("-dev.", ".dev") == __version__
    assert importlib.metadata.version("skill-eval") == __version__


def test_a_release_version_is_the_newest_release_in_the_changelog():
    """v0.2.0 and v0.3.0 were tagged with the version still at 0.1.0, so every result
    they produced recorded the wrong harness_version."""
    released = re.findall(r"^## \[(\d+\.\d+\.\d+)\]", (ROOT / "CHANGELOG.md").read_text(), re.M)
    if ".dev" not in __version__:
        assert __version__ == released[0]


def test_the_manifest_names_the_repository_the_marketplace_entry_points_to():
    """The georgeracu marketplace lists this plugin with a GitHub source, so the manifest
    must name that repository. A second marketplace file here would offer the same plugin
    under a second name."""
    plugin = manifest(PLUGIN)
    assert plugin["author"]["name"] == "George Racu"
    assert plugin["homepage"] == "https://github.com/georgeracu/skill-eval"
    assert plugin["repository"] == "https://github.com/georgeracu/skill-eval"
    assert not (ROOT / ".claude-plugin" / "marketplace.json").exists()


def test_the_entry_point_is_runnable_as_a_bare_command():
    """The plugin's bin/ reaches the Bash tool's PATH, so this file is what every
    command in the prose resolves to. A lost mode bit breaks all of them at once."""
    assert os.access(ENTRY_POINT, os.X_OK), "bin/skill-eval is not executable"
    assert ENTRY_POINT.read_text(encoding="utf-8").startswith("#!/usr/bin/env python3")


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
def test_every_invocation_the_prose_prints_would_parse(name):
    """Every command line in the prose, run through the parser that will receive it.

    A flag renamed, dropped, or given different choices leaves the prose printing a
    command that errors -- or, for --model, one that quietly measures the ambient
    model instead of the named one."""
    for verb, words in invocations(name):
        assert verb in set(subparsers()), f"{name} names a command the CLI does not have: {verb}"
        try:
            build_parser().parse_args([verb, *words])
        except SystemExit:
            printed = " ".join(["skill-eval", verb, *words])
            pytest.fail(f"{name} prints a command the CLI refuses: {printed}")


def test_every_command_the_cli_has_is_documented():
    documented = {verb for name in COMPANIONS for verb, _ in invocations(name)}
    assert set(subparsers()) <= documented, "the CLI has a verb the operator prose never mentions"


@pytest.mark.parametrize(("verb", "flag"), sorted(REQUIRED_FLAGS))
def test_the_flags_a_wrong_answer_depends_on_stay_required(verb, flag):
    action = next(a for a in subparsers()[verb]._actions if flag in a.option_strings)
    assert action.required, f"skill-eval {verb} {flag} is no longer required"


@pytest.mark.parametrize("name", COMPANIONS)
def test_every_link_the_prose_makes_resolves(name):
    for link in LINK.findall((SKILL_DIR / name).read_text(encoding="utf-8")):
        target, _, fragment = link.strip().partition("#")
        path = SKILL_DIR / target if target else SKILL_DIR / name
        assert path.exists(), f"{name} links to a missing {target}"
        if fragment and path.suffix == ".md":
            headings = {anchor(h) for h in HEADING.findall(path.read_text(encoding="utf-8"))}
            assert fragment in headings, f"{name} links to a missing anchor #{fragment}"


@pytest.mark.parametrize("path", PUBLISHED, ids=lambda p: str(p.relative_to(ROOT)))
def test_published_files_carry_no_local_environment(path):
    """This repository is public under a personal identity. A path from the machine it
    was written on would disclose the machine and the employer permanently."""
    raw = path.read_text(encoding="utf-8")
    for marker in ("/Users/", "/home/", "/private/", "CloudStorage", "OneDrive"):
        assert marker not in raw, f"{path.name} leaks {marker}"


def test_the_reference_reproduces_the_judge_instructions_the_harness_actually_sends(tmp_path):
    """REFERENCE.md prints the judging prompt and says it is reproduced verbatim, and a
    model reads that rather than the source. It drifted the first time the prompt changed:
    two sentences were added to `compose_prompt` and the reproduction kept the old shape,
    so the file documented a prompt that had not been sent for several commits.

    Compared from `## How to answer` down, which is the instruction block. Above it the
    reproduction carries placeholders where a real prompt carries the case, and below it
    nothing else is added. Whitespace is collapsed because the file hard-wraps and the
    prompt does not.
    """
    from skill_eval import judge

    composed = judge.compose_prompt(
        {"prompt": "Format the release note.", "expected_output": "It is tidy."},
        {"A": "answer a", "B": "answer b"},
        "attempt-XYZ",
    )
    block = re.search(
        r"### Judge.*?```text\n(.*?)\n```", (SKILL_DIR / "REFERENCE.md").read_text(), re.S
    )
    assert block, "REFERENCE.md no longer prints the judging prompt at all"

    def instructions(text):
        marked = re.sub(r"attempt-(?:<random>|[A-Za-z0-9]+)", "attempt-M", text)
        return " ".join(marked.split("## How to answer", 1)[1].split())

    assert instructions(composed) == instructions(block.group(1)), (
        "REFERENCE.md's judging instructions are not the ones compose_prompt sends"
    )


def test_the_reference_reproduces_the_runner_prompt_the_harness_actually_sends():
    """The companion to the judge-prompt test, for the same reason. REFERENCE.md prints the
    runner prompt and says it is the whole of it, and a model reads that rather than
    `runner.py`. One static string is unlikely to drift on its own, but the file's claim is
    that nothing else is appended, and that claim breaks the moment anything is.
    """
    from skill_eval import runner

    block = re.search(
        r"### Runner.*?```text\n(.*?)\n```", (SKILL_DIR / "REFERENCE.md").read_text(), re.S
    )
    assert block, "REFERENCE.md no longer prints the runner prompt at all"

    printed = [line for line in block.group(1).splitlines() if line.strip()]
    assert printed[0] == "<prompt from evals.json, verbatim>", (
        "the reproduction no longer marks where the case prompt goes"
    )
    assert printed[1:] == [runner.OUTPUT_INSTRUCTION], (
        "REFERENCE.md's runner prompt is not what runner.py appends"
    )
