"""A whole iteration with no model in it.

The fake serves both halves of the loop: the case prompts from canned replies, and
the judge prompt from the attempts themselves. It is never told which arm it is
serving -- the with-skill reply differs because the staged SKILL.md reaches the
sandbox, and the judge's verdict differs because one attempt says what the expected
outcome asks for.
"""

import json

from skill_eval import runner
from skill_eval.adapters import RunResult
from skill_eval.adapters.fake import Canned, FakeAdapter

MARKER = "two spaces"
SKILL_BODY = f"# example-formatter\nIndent every line with {MARKER}.\n"
SKILL_NAME = "example-formatter"

CASES = [
    {
        "id": 1,
        "slug": "release-note",
        "prompt": "Format the release note.",
        "expected_output": f"A note indented with {MARKER}.",
        "assertions": {"must_include": [MARKER], "must_not_include": ["a tab character"]},
        "expected_files": ["note.md"],
    },
    {
        "id": 2,
        "slug": "changelog",
        "prompt": "Format the changelog entry.",
        "expected_output": f"An entry indented with {MARKER}.",
        "assertions": {"must_include": [MARKER]},
        "expected_files": ["changelog.md"],
    },
    {
        "id": 3,
        "slug": "readme",
        "prompt": "Format the readme section.",
        "expected_output": f"A section indented with {MARKER}.",
        "assertions": {"must_include": [MARKER]},
        "expected_files": ["readme.md"],
    },
]

PACK = {"skill_name": SKILL_NAME, "evals": CASES}

CONFIGS = ("with_skill", "without_skill", "old_skill")


def make_skill(tmp_path, name=SKILL_NAME, body=SKILL_BODY, pack=None):
    skill = tmp_path / name
    (skill / "evals").mkdir(parents=True)
    (skill / "SKILL.md").write_text(body, encoding="utf-8")
    (skill / "evals" / "evals.json").write_text(
        json.dumps(pack or PACK, indent=2), encoding="utf-8"
    )
    return skill


def canned(cases=CASES):
    """One reply per case: the answer, then whatever skill was staged."""
    return {
        runner.compose_prompt(case): Canned(
            text="Done.\n{skill}",
            files={name: "  formatted\n" for name in case["expected_files"]},
        )
        for case in cases
    }


class Loop(FakeAdapter):
    """Answers case prompts from the canned replies and judge prompts with verdicts."""

    def __init__(self, responses=None, marker=MARKER, watching=None):
        super().__init__(responses if responses is not None else canned())
        self.marker = marker
        self.watching = watching
        self.judge_calls = []
        self.seen = []

    def run(self, spec):
        self.seen.append(self._observe(spec))
        if "## Attempt A" in spec.prompt:
            self.judge_calls.append(spec)
            return self.judge(spec)
        return super().run(spec)

    def judge(self, spec):
        verdicts = {
            label: {"passed": self.marker in body, "reasoning": f"attempt {label} read"}
            for label, body in attempts(spec.prompt).items()
        }
        return RunResult(
            text=json.dumps(verdicts),
            duration_ms=900,
            input_tokens=500,
            output_tokens=60,
            model=spec.model,
            model_canonical=spec.model,
        )

    def _observe(self, spec):
        return {
            "prompt": spec.prompt,
            "cwd": str(spec.cwd),
            "skill_dir": str(spec.skill_dir) if spec.skill_dir else None,
            "manifests": manifests(self.watching) if self.watching else [],
        }


def attempts(prompt):
    """Split a judge prompt back into the two attempt bodies."""
    head, _, rest = prompt.partition("## Attempt A\n\n")
    body_a, _, rest = rest.partition("## Attempt B\n\n")
    body_b, _, _ = rest.partition("## How to answer")
    return {"A": body_a, "B": body_b}


def manifests(iteration_dir):
    return sorted(path.parent.name for path in iteration_dir.rglob("manifest.json"))
