"""A runtime that never leaves the process.

Everything above the adapter can then be tested without tokens, network or
authentication, which is what makes the blindness invariants testable at all: a
seeded iteration can be run hundreds of times to show that arm assignment and
judge ordering are independent, and that costs nothing.

A canned reply may carry ``{skill}``, which is replaced by the staged SKILL.md and
by nothing at all when no bundle was staged. The with-skill arm therefore differs
from the baseline for the same reason it does in a real run -- the skill reached
the sandbox -- rather than because the fake was told which arm it was serving,
which it never is.
"""

import uuid
from dataclasses import dataclass, field

from . import Check, Health, RunResult, RunSpec, refuse_settings

SKILL_PLACEHOLDER = "{skill}"
MODES = ("ok", "fail", "timeout", "denied")


@dataclass
class Canned:
    text: str = ""
    mode: str = "ok"
    duration_ms: int = 1200
    input_tokens: int = 1000
    output_tokens: int = 200
    files: dict[str, str] = field(default_factory=dict)
    """Written under the sandbox's outputs/, so expected_files can be exercised."""
    activates: bool | None = None
    """Whether the run loads the skill, which it can only do when one was staged.
    None leaves activation unknown, as a runtime with no session record does."""


class FakeAdapter:
    name = "fake"
    sandbox = "tmpdir, no runtime"
    supports_settings = False

    def __init__(self, responses: dict[str, Canned] | None = None):
        self.responses = dict(responses or {})
        self.calls: list[RunSpec] = []
        self.sessions: dict[str, bool | None] = {}
        self.tools: dict[str, list[dict]] = {}

    def version(self) -> str:
        return "fake"

    def check(self, model: str | None = None) -> Health:
        return Health(
            adapter=self.name,
            checks=[Check("canned responses", True, f"{len(self.responses)} prompt(s) registered")],
        )

    def run(self, spec: RunSpec) -> RunResult:
        self.calls.append(spec)
        if not self.supports_settings:
            refuse_settings(self.name, spec)
        canned = self.responses.get(spec.prompt)
        if canned is None:
            return RunResult(failure="fake: no canned response for this prompt", exit_code=1)
        if canned.mode not in MODES:
            return RunResult(failure=f"fake: unknown mode {canned.mode!r}", exit_code=1)

        if canned.mode == "timeout":
            return RunResult(
                failure=f"timed out after {spec.timeout_seconds:g}s",
                model=spec.model,
                model_canonical=spec.model,
            )

        session_id = str(uuid.uuid4())
        self.sessions[session_id] = (
            None if canned.activates is None else canned.activates and spec.skill_dir is not None
        )
        self.tools[session_id] = (
            [{"tool": "read", "path": str(spec.skill_dir / "SKILL.md")}] if spec.skill_dir else []
        )
        text = canned.text.replace(SKILL_PLACEHOLDER, _staged_skill(spec))
        for relative, content in canned.files.items():
            target = spec.cwd / "outputs" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

        denied = canned.mode == "denied"
        denials = [{"tool_name": "Write", "reason": "fake denial"}] if denied else []
        failure = "exit 1" if canned.mode == "fail" else None

        return RunResult(
            text=text,
            duration_ms=canned.duration_ms,
            input_tokens=canned.input_tokens + _skill_cost(spec),
            output_tokens=canned.output_tokens,
            model=spec.model,
            model_canonical=spec.model,
            cost_usd=0.0,
            permission_denials=denials,
            exit_code=1 if canned.mode == "fail" else 0,
            failure=failure,
            session_id=session_id,
            raw={"adapter": self.name, "mode": canned.mode},
        )

    def activated(self, session_id: str, skill_name: str) -> bool | None:
        return self.sessions.get(session_id)

    def tool_calls(self, session_id: str) -> list[dict] | None:
        return self.tools.get(session_id)


def _staged_skill(spec: RunSpec) -> str:
    if spec.skill_dir is None:
        return ""
    path = spec.skill_dir / "SKILL.md"
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def _skill_cost(spec: RunSpec) -> int:
    """A staged skill costs input tokens. Roughly four characters each, which is
    wrong in detail and right in the only way that matters here: the arm carrying a
    skill reports a larger input than the arm without one."""
    return len(_staged_skill(spec)) // 4
