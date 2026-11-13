"""Runtime adapters.

The harness reaches a model runtime only through this protocol, which is what keeps
everything above it -- staging, grading, blinding, aggregation -- free of any one
CLI's conventions. A second runtime is then an adapter rather than a rewrite, and
that portability is the half of this project worth owning.

Environment is allowlisted rather than inherited. A spawned run otherwise starts
with the caller's GitHub token, cloud credentials and everything else in the shell,
none of which an eval case has any business reaching.
"""

import importlib
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from .. import SkillEvalError

DEFAULT_ADAPTER = "claude_code"
DEFAULT_TIMEOUT = 900.0
DEFAULT_JUDGE_TIMEOUT = 180.0
"""A judge call is one short reply about work already done, not the work itself, so it
does not need a run-sized budget. A hung judge call under the shared timeout held the
whole pipeline for up to ``DEFAULT_TIMEOUT`` on every pair; this is the doctor probe's
own timeout, already measured as enough for one small round trip."""

ADAPTERS = {
    "fake": "skill_eval.adapters.fake:FakeAdapter",
    "claude_code": "skill_eval.adapters.claude_code:ClaudeCodeAdapter",
    "pi": "skill_eval.adapters.pi:PiAdapter",
}

BASE_ENV = ("PATH", "HOME", "LANG", "LC_ALL", "LC_CTYPE", "TMPDIR", "TZ")
"""The minimum a process needs to start. Everything else an adapter must ask for."""


class AdapterError(SkillEvalError):
    """The runtime cannot be reached or is configured in a way the harness refuses."""


def allowlisted_env(
    names: tuple[str, ...] = (),
    prefixes: tuple[str, ...] = (),
    source: dict[str, str] | None = None,
) -> dict[str, str]:
    environ = os.environ if source is None else source
    return {
        key: value
        for key, value in environ.items()
        if key in BASE_ENV or key in names or key.startswith(prefixes or ())
    }


@dataclass(frozen=True)
class RunSpec:
    """One invocation.

    The contract between the harness and an adapter: ``skill_dir`` is the staged
    bundle the run must see -- an adapter reads it, points the runtime at it, or
    both, but never writes into it, since a run measured with a mutated bundle is
    not measuring the bundle it was handed. ``skill_root`` is a scratch directory
    an adapter may write its own runtime metadata into -- a plugin manifest, a
    session file, whatever the runtime needs beside the bundle -- and it is never
    inside ``skill_dir``, so nothing an adapter writes there can leak into what the
    run sees as the skill.

    ``json_schema`` is the shape the reply must take. An adapter whose runtime can
    enforce one passes it on, so a malformed reply never reaches the parser; one that
    cannot ignores it, and the prompt still states the shape.

    ``settings`` is a runtime settings file from the eval pack, set on runner calls
    and never on judge calls. It widens what a run may do, so an adapter that cannot
    pass it on refuses rather than run the case under different permissions.
    """

    prompt: str
    cwd: Path
    model: str
    timeout_seconds: float = DEFAULT_TIMEOUT
    skill_dir: Path | None = None
    skill_root: Path | None = None
    json_schema: dict | None = None
    settings: Path | None = None

    def __post_init__(self) -> None:
        if not self.model:
            raise AdapterError(
                "RunSpec needs an explicit model; a run that inherits the ambient one "
                "makes the runner model an environment artefact and the benchmark "
                "impossible to reproduce"
            )


@dataclass(frozen=True)
class RunResult:
    """What came back. ``failure`` set means the envelope says the run is not
    scoreable: it timed out, exited non-zero, or stopped short of its own answer.

    A tool denial is not one of those and is not judged here. It is recorded in
    ``denied_tools`` and read by the runner, which is the only place that knows
    whether the run came back with anything to grade.

    ``text`` is the model's answer and only ever that. Anything the runtime itself
    printed goes in ``diagnostics``, which is written where the grader does not look:
    runtime chatter is arm-correlated -- only the skill arms pass ``--plugin-dir`` --
    so a complaint about that flag in a graded file is a configuration label in
    everything but name.
    """

    text: str = ""
    diagnostics: str = ""
    stderr: str = ""
    duration_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    model: str | None = None
    model_canonical: str | None = None
    cost_usd: float | None = None
    permission_denials: list = field(default_factory=list)
    exit_code: int = 0
    stop_reason: str | None = None
    subtype: str | None = None
    num_turns: int | None = None
    duration_api_ms: int | None = None
    failure: str | None = None
    session_id: str | None = None
    """The runtime session this run was pinned to, if the runtime keeps one. The same
    kind of value in both arms, so it can sit in ``timing.json`` before the manifest
    does; the trajectory it points to is only read after."""
    raw: dict = field(default_factory=dict)

    @property
    def denied_tools(self) -> list[str]:
        return sorted({denial.get("tool_name", "unknown") for denial in self.permission_denials})

    @property
    def ok(self) -> bool:
        return self.failure is None

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens

    def timing(self) -> dict:
        """The per-run record.

        ``failure`` is the field aggregation refuses to score past, so everything
        that could explain a failure is recorded beside it rather than collapsed
        into a count: which tools were denied, how the run stopped, what the runtime
        said on the way out.
        """
        return {
            "duration_ms": self.duration_ms,
            "duration_api_ms": self.duration_api_ms,
            "total_tokens": self.total_tokens,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cost_usd": self.cost_usd,
            "model": self.model,
            "model_canonical": self.model_canonical,
            "exit_code": self.exit_code,
            "stop_reason": self.stop_reason,
            "subtype": self.subtype,
            "num_turns": self.num_turns,
            "permission_denials": self.denied_tools,
            "stderr": self.stderr[-500:],
            "failure": self.failure,
            "session_id": self.session_id,
        }


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class Health:
    adapter: str
    checks: list[Check]

    @property
    def ok(self) -> bool:
        return all(check.ok for check in self.checks)

    def as_dict(self) -> dict:
        return {
            "adapter": self.adapter,
            "ok": self.ok,
            "checks": [
                {"name": check.name, "ok": check.ok, "detail": check.detail}
                for check in self.checks
            ],
        }


class Adapter(Protocol):
    name: str

    supports_settings: bool
    """Whether ``run`` honours ``RunSpec.settings``. Read before any run is spent."""

    sandbox: str
    """How this runtime is confined, named as a mechanism rather than as a claim.
    It goes into the provenance block, where a reader has to be able to tell what
    the number was measured under."""

    def version(self) -> str | None: ...

    def check(self, model: str | None = None) -> Health: ...

    def run(self, spec: RunSpec) -> RunResult: ...


def get(name: str, **kwargs) -> Adapter:
    if name not in ADAPTERS:
        known = ", ".join(sorted(ADAPTERS))
        raise AdapterError(f"unknown adapter {name!r}; known adapters are {known}")
    module_name, attribute = ADAPTERS[name].split(":")
    cls = getattr(importlib.import_module(module_name), attribute)
    if kwargs.get("bare") and not getattr(cls, "supports_bare", False):
        raise AdapterError(f"{name} has no bare mode")
    return cls(**kwargs)


def refuse_settings(adapter_name: str, spec: RunSpec) -> None:
    if spec.settings is not None:
        raise AdapterError(f"{adapter_name} cannot honour runner_settings")
