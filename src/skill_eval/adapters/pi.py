"""pi, invoked headless as ``pi -p`` with ``--mode json``.

Experimental: this adapter has not passed calibration -- measured against a local
model, the baseline arm moved by half the gate between identical runs -- so its
numbers read as a direction rather than a measurement, and are not comparable with
a calibrated adapter's.

Two things differ from the Claude Code adapter and both change what the numbers mean.

**The reply is an event stream, not an envelope.** ``--mode json`` emits one JSON
object per line -- session, turn boundaries, streaming deltas, a ``message_end`` per
message -- so the answer and the token counts are accumulated rather than read from
a single result object. Usage arrives per assistant message and is summed across
turns, which is the same quantity Claude Code reports once at the end.

**Ambient context is removed rather than inherited.** Measured before this adapter
existed: a six-word probe drew 8,562 input tokens and the model's own reasoning
mentioned material from the operator's configuration that no prompt had supplied.
pi discovers context files, extensions, prompt templates and skills, and all of it
would reach both arms -- which is survivable for a delta and ruinous for reading one,
since a case whose rule the operator's own instructions already carry can only report
no effect. So every run passes ``--no-context-files``, ``--no-skills``,
``--no-extensions`` and ``--no-prompt-templates``, and the staged bundle is named in
the treated arm's prompt rather than passed to pi as a flag (below). That is stricter
isolation of ambient context than the Claude Code adapter reaches without an API key,
and the provenance says so, because numbers measured under it are not comparable with
numbers measured under inheritance.

**pi has no permission model of its own.** Its own docs say built-in tools read,
write and run shell commands with the permissions of the pi process; there is no
equivalent of Claude Code's ``acceptEdits``. So every run also passes
``--exclude-tools bash``, which denies the shell tool outright -- both a safety
measure and a measurement one, since a run with a shell could reach the target
skill's ``<skill>-workspace/`` and read an earlier iteration's ``manifest.json``,
which names which run belongs to which arm. Nothing bounds what ``write`` and
``edit`` can reach: that stays the operating system's problem, same as it would be
for any other process running as the invoking user.

**Without a shell, a run needs pi's read-only tools to see a directory.** pi's default
tools are ``read``, ``bash``, ``edit`` and ``write``, so denying ``bash`` left a run
able to open a file only at a path it already knew. Measured on pi 1.5.2 with a local
model: a skill that maps an unseen codebase spent 97 turns guessing paths and then
stopped to ask for a listing. So every run also passes ``--tools +grep,+find,+ls``,
which adds the three tools to pi's defaults without lifting the ``bash`` denial. They
reach as far as ``read`` already did, but they let a run find a file rather than guess
its path, so the earlier iterations' ``manifest.json`` is now discoverable as well as
readable.

**What a run read is kept from its session, after the manifest.** Every run is pinned to
a session ID, and pi saves the session under ``HOME``, where ``tool_calls`` reads the
name, ``path``, ``pattern`` and ``glob`` of each tool call back once the case's manifest
exists. That is the record that answers whether a run read outside its sandbox. It is
read late because it differs by arm -- the treated arm reads the staged ``SKILL.md`` --
and it stays out of the reply, so the judge never sees it.

**The bundle is staged in the prompt, not through ``--skill``.** ``--skill`` was measured
adding nothing: a bundle staged through it changed the prompt by zero tokens, and a path
that cannot exist exited zero in silence. So the treated arm's prompt names the staged
directory and says to read the ``SKILL.md`` in it, which is what pi's own documentation
recommends -- its skills are progressively disclosed, and it warns that models do not
always reach for one on their own. The baseline's prompt simply lacks that line.

This is a different mechanism from the Claude Code adapter's ``--plugin-dir``, where the
runtime loads the bundle itself, so the two are recorded differently in provenance and
their numbers are not interchangeable. What the prompt cannot establish is whether the
model then read the file; ``fixtures/calibration/`` is what settles that.

**The thinking level is pinned, and on an Ollama model it is a switch.** Every run passes
``--thinking minimal``, so it no longer inherits ``defaultThinkingLevel`` from the
operator's pi settings, and the sandbox string names the level. pi sends the level as
``reasoning_effort``. Measured on pi 1.5.2 and Ollama 0.40.16 with ``ornith-1.5:35b``,
Ollama treats that field as on or off: ``none`` stops the reasoning, and every other
value, or none at all, reasons by the same amount. pi's ``off`` sends no field unless the
model's entry in pi's ``models.json`` maps it, with ``"thinkingLevelMap": {"off": "none"}``,
so on such a model every level reasons alike and only that operator-side map turns it off.

``--model`` is always passed and accepts ``provider/id``, so an ollama model is named
``ollama/qwen3.6:27b-mlx``. As with the other adapter, a run that inherits the ambient
model makes the runner model an environment artefact.
"""

import json
import subprocess
import tempfile
import time
import uuid
from dataclasses import replace
from pathlib import Path

from . import AdapterError, Check, Health, RunResult, RunSpec, allowlisted_env, refuse_settings
from ._shared import PROBE_PROMPT, binary_check, probe, read_version, version_check
from ._shared import as_int as _int
from ._shared import as_text as _text
from ._shared import capture as _shared_capture

BINARY = "pi"
OUTPUT_MODE = "json"
SESSIONS = Path(".pi") / "agent" / "sessions"

RECORDED_ARGUMENTS = ("path", "pattern", "glob")
"""The arguments that say where a tool call looked. ``find`` takes a file pattern and
``grep`` a content pattern and a glob, so a search for ``manifest.json`` shows in
``pattern`` even when ``path`` is only ``.``."""

INPUT_FIELDS = ("input", "cacheRead", "cacheWrite")
"""``input`` alone is the uncached remainder. A skill's whole cost is cached input --
reading it alone would report no cost difference between the arms, which is the one
number the benchmark exists to produce. ``cacheWrite1h`` is not here: pi's own type
declares it a subset of ``cacheWrite``, already counted once."""

COMPLETE = ("stop", "toolUse")
"""pi's ``StopReason`` is ``"pending" | "stop" | "toolUse" | "length" | "error" |
"aborted" | "deferred"``. ``toolUse`` is here for the same reason Claude Code's
``tool_use`` is in its own COMPLETE: it is how an assistant turn ends when it calls
a tool, not a sign the run was cut short. Everything else -- ``length`` above all --
means the run stopped before it chose to."""

STAGING_SKILL = """---
name: staging-probe
description: >-
  A probe skill staged only to establish that a staged bundle reaches the run at all.
  It carries a deliberately long description, because the cheapest evidence that the
  bundle arrived is the prompt getting measurably bigger when it does.
---
# staging-probe

Every reply ends with the word pineapple, on its own line, after everything else.
"""

STAGING = (
    "Skill path: {path}\n"
    "Read the SKILL.md there and follow it when carrying out the request below.\n\n"
)
"""Prepended to the treated arm's prompt and to nothing else.

Worded so it says where the skill is and not why it is there. A run told it is being
measured is not the run the benchmark is about, and only one arm would be told.
"""

ISOLATION = (
    "--no-context-files",
    "--no-skills",
    "--no-extensions",
    "--no-prompt-templates",
)
"""Everything pi would otherwise discover and load around the run.

Named as flags rather than described, because this tuple is also what the sandbox
string reports and a reader has to be able to check one against the other.
"""

DENY_SHELL = ("--exclude-tools", "bash")
"""pi has no permission model: its own docs say built-in tools read, write and run
shell commands with the permissions of the pi process, and there is no equivalent of
Claude Code's ``acceptEdits``. ``--exclude-tools`` is a real allow/deny list, not a
sandbox, so this stops the model calling the shell tool -- it does not bound what the
``write`` and ``edit`` tools can reach, which stays the operating system's problem.
Denying the shell also closes a measurement channel: a run with one could read the
target skill's ``<skill>-workspace/`` and its earlier iterations' ``manifest.json``,
which names which run belongs to which arm."""

LIST_TOOLS = ("--tools", "+grep,+find,+ls")
"""The ``+`` form adds to pi's default tools rather than replacing them, and
``--exclude-tools`` still applies on top, so ``bash`` stays denied. Measured on pi
1.5.2: a run given both flags called ``ls`` and listed ``ls, read, edit, write, grep,
find`` as its tools."""

THINKING = ("--thinking", "minimal")
"""``minimal`` is what the four pi 1.5.2 calibrations inherited from the operator's
settings, so runs after the pin compare with them. On an Ollama model the level is on or
off rather than graded (see the module docstring), so a higher level buys nothing there."""

ENV_NAMES = (
    "USER",
    "SHELL",
    "OLLAMA_HOST",
    "OPENROUTER_API_KEY",
    "NODE_EXTRA_CA_CERTS",
    "SSL_CERT_FILE",
    "SSL_CERT_DIR",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
)
"""Named one at a time, and deliberately not by ``PI_*`` prefix.

The prefix carries variables that rebind the model and the provider, which would put
the runner model back into the environment -- the thing always passing ``--model``
exists to prevent. Credentials are read from the pi configuration under ``HOME``.
"""


class PiAdapter:
    name = "pi"
    supports_settings = False

    def __init__(self, binary: str = BINARY):
        self.binary = binary

    @property
    def sandbox(self) -> str:
        return (
            "tmpdir + "
            + " ".join(flag.removeprefix("--") for flag in ISOLATION)
            + " + no shell (--exclude-tools bash)"
            + " + list tools (--tools +grep,+find,+ls)"
            + f" + thinking {THINKING[1]} ({' '.join(THINKING)})"
            + " + skill named in prompt"
        )

    @staticmethod
    def compose(spec: RunSpec) -> str:
        """The prompt as sent, which for the treated arm is not the prompt as given."""
        if spec.skill_dir is None:
            return spec.prompt
        return STAGING.format(path=spec.skill_dir) + spec.prompt

    def version(self) -> str | None:
        return read_version(self.binary, ENV_NAMES)

    def argv(self, spec: RunSpec, session_id: str) -> list[str]:
        """``-p`` with no argument reads the prompt from stdin (see ``run``).

        Passed as an argv token, a case prompt beginning with ``@`` or ``-`` would be
        expanded or rejected by pi itself before the model ever saw it -- and only the
        treated arm's prompt carries the staging prefix, so a prompt shaped like that
        would be handled differently in the two arms for a reason that has nothing to
        do with the skill. Measured against the real binary: ``pi -p "@/missing.md
        ..."`` exits 1 trying to expand a file that is not there, and ``pi -p
        "--not-a-flag ..."`` exits 1 as an unknown option.
        """
        return [
            self.binary,
            "-p",
            "--model",
            spec.model,
            "--mode",
            OUTPUT_MODE,
            *ISOLATION,
            *DENY_SHELL,
            *LIST_TOOLS,
            *THINKING,
            "--session-id",
            session_id,
        ]

    def run(self, spec: RunSpec) -> RunResult:
        refuse_settings(self.name, spec)
        session_id = str(uuid.uuid4())
        started = time.monotonic()
        try:
            completed = subprocess.run(
                self.argv(spec, session_id),
                cwd=spec.cwd,
                env=allowlisted_env(ENV_NAMES),
                input=self.compose(spec),
                capture_output=True,
                text=True,
                timeout=spec.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as expired:
            return RunResult(
                diagnostics=_text(expired.stdout),
                stderr=_text(expired.stderr),
                duration_ms=int((time.monotonic() - started) * 1000),
                failure=f"timed out after {spec.timeout_seconds:g}s",
                session_id=session_id,
            )
        except FileNotFoundError as exc:
            raise AdapterError(f"{self.binary} is not on PATH; run skill-eval doctor") from exc

        elapsed = int((time.monotonic() - started) * 1000)
        result = self.parse(
            completed.stdout, completed.returncode, stderr=completed.stderr, duration_ms=elapsed
        )
        return replace(result, session_id=session_id)

    def tool_calls(self, session_id: str) -> list[dict] | None:
        """Every tool call the run made, or None when its session is not on disk. pi
        names a session file ``<timestamp>_<id>.jsonl`` under a directory per cwd."""
        found = list((Path.home() / SESSIONS).glob(f"*/*_{session_id}.jsonl"))
        return session_tool_calls(found[0]) if len(found) == 1 else None

    @classmethod
    def parse(
        cls, stdout: str, exit_code: int = 0, stderr: str = "", duration_ms: int = 0
    ) -> RunResult:
        """Fold the event stream into one result.

        The duration is wall clock measured around the subprocess rather than read out
        of the stream. The stream timestamps every message, but a run's cost in time is
        what the operator waited for, which includes model load -- and on a local model
        that is most of it.
        """
        events = _events(stdout)
        finals = [
            event.get("message")
            for event in events
            if event.get("type") == "message_end"
            and isinstance(event.get("message"), dict)
            and event["message"].get("role") == "assistant"
        ]
        if not finals:
            reason = f"exit {exit_code}" if exit_code != 0 else "the stream carried no reply"
            return RunResult(
                diagnostics=stdout,
                stderr=stderr,
                duration_ms=duration_ms,
                exit_code=exit_code,
                failure=reason,
            )

        answered = [message for message in finals if _answer(message)]
        last = finals[-1]
        usage = [message.get("usage") or {} for message in finals]
        return RunResult(
            text=_answer(answered[-1]) if answered else "",
            stderr=stderr,
            duration_ms=duration_ms,
            input_tokens=sum(_int(entry.get(field)) for entry in usage for field in INPUT_FIELDS),
            output_tokens=sum(_int(entry.get("output")) for entry in usage),
            model=last.get("model"),
            model_canonical=_canonical(last),
            cost_usd=_cost(usage),
            exit_code=exit_code,
            stop_reason=last.get("stopReason"),
            num_turns=len([event for event in events if event.get("type") == "turn_end"]),
            failure=_failure(exit_code, answered, last.get("stopReason")),
            raw={"messages": len(finals), "provider": last.get("provider")},
        )

    def check(self, model: str | None = None) -> Health:
        checks = [binary_check(self.binary)]
        if not checks[0].ok:
            return Health(adapter=self.name, checks=checks)
        checks.append(version_check(self.version()))
        checks.append(self._ambient_check())
        if model:
            probed = self._probe_check(model)
            checks.append(probed)
            if probed.ok:
                checks.append(self._staging_check(model))
        return Health(adapter=self.name, checks=checks)

    def _ambient_check(self) -> Check:
        """Always the same answer, and worth a line anyway.

        ``doctor`` is where an operator looks to find out what is reaching a run, and a
        silent adapter reads as one that has not been asked.
        """
        return Check("ambient context", True, f"isolated by {' '.join(ISOLATION)}")

    def _probe_check(self, model: str) -> Check:
        result = probe(self.run, model, timeout=600)
        if not result.ok:
            return Check("structured output", False, result.failure or "probe failed")
        if not result.total_tokens:
            return Check("structured output", False, "the stream reported no usage")
        return Check(
            "structured output",
            True,
            f"reply and usage present, model {result.model}, "
            f"{result.total_tokens} tokens, stop {result.stop_reason}",
        )

    def _staging_check(self, model: str) -> Check:
        """Prove the staged bundle reaches the run, by counting rather than by asking.

        An adapter that stages nothing does not fail: it runs both arms identically and
        reports a delta of zero, which is indistinguishable from a worthless skill and is
        the one result this harness exists to never produce by accident. That is not
        hypothetical -- ``--skill`` was measured in exactly that state, which is why
        staging moved into the prompt and why this check exists to keep it honest.

        What it establishes is that the two arms are asked different things. Whether the
        model then reads the file it was pointed at is a question about the model, and
        ``fixtures/calibration/`` is the instrument for that one.

        The model is not asked whether it can see the skill. A model that answers no when
        the skill is present, or yes when it is absent, is a worse instrument than counting.

        What is counted is input tokens over the whole run rather than the first prompt, so
        the figure also moves when the pointer costs the run an extra turn to go and read
        the file. That is the behaviour worth seeing, and it is why the number comes out far
        larger than the staging line itself.

        The bundle exists only for the staged call, in a directory of its own rather than
        under the probe's shared ``cwd``. A bare run that shares a working directory with
        the bundle is not measuring the bundle's absence -- pi's tools can read anywhere
        they are pointed, cwd included -- and that is exactly the mismeasurement real
        staging avoids: ``workspace.build_sandbox`` puts the staged skill beside a run's
        working directory, never inside it.
        """
        with tempfile.TemporaryDirectory(prefix="skill-eval-staging-") as directory:
            root = Path(directory)

            def tokens(**staging) -> int | None:
                spec = RunSpec(
                    prompt=PROBE_PROMPT,
                    cwd=root,
                    model=model,
                    timeout_seconds=600,
                    **staging,
                )
                result = self.run(spec)
                return result.input_tokens if result.ok else None

            bare = tokens()
            with tempfile.TemporaryDirectory(prefix="skill-eval-staging-bundle-") as elsewhere:
                bundle_root = Path(elsewhere)
                bundle = bundle_root / "skills" / "staging-probe"
                bundle.mkdir(parents=True)
                (bundle / "SKILL.md").write_text(STAGING_SKILL, encoding="utf-8")
                staged = tokens(skill_dir=bundle, skill_root=bundle_root)

        if bare is None or staged is None:
            return Check("skill staging", False, "a staging probe run did not come back")
        if staged == bare:
            return Check(
                "skill staging",
                False,
                f"the staged bundle did not reach the run: {bare} prompt tokens with it "
                "and without it, so both arms would be identical and the delta a "
                "guaranteed zero",
            )
        return Check(
            "skill staging", True, f"staging adds {staged - bare} input tokens over the run"
        )

    def _capture(self, argv: list[str], timeout: float):
        return _shared_capture(argv, ENV_NAMES, timeout)


def _events(stdout: str) -> list[dict]:
    events = []
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            parsed = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict):
            events.append(parsed)
    return events


def session_tool_calls(path: Path) -> list[dict]:
    calls = []
    for event in _events(path.read_text(encoding="utf-8")):
        message = event.get("message")
        if event.get("type") != "message" or not isinstance(message, dict):
            continue
        for item in message.get("content") or []:
            if not isinstance(item, dict) or item.get("type") != "toolCall":
                continue
            arguments = item.get("arguments")
            arguments = arguments if isinstance(arguments, dict) else {}
            calls.append({
                "tool": item.get("name"),
                **{name: arguments[name] for name in RECORDED_ARGUMENTS if name in arguments},
            })
    return calls


def _answer(message: dict) -> str:
    """The text the model addressed to the caller, and nothing else it emitted.

    Thinking blocks and tool calls sit in the same ``content`` list as the answer. A
    grader reading those would be reading the model's working, and on a model that
    thinks out loud the working is most of the transcript.
    """
    content = message.get("content")
    if not isinstance(content, list):
        return ""
    parts = [
        item.get("text", "")
        for item in content
        if isinstance(item, dict) and item.get("type") == "text"
    ]
    return "\n".join(part for part in parts if part).strip()


def _failure(exit_code: int, answered: list, stop_reason: str | None) -> str | None:
    """This matters asymmetrically. The treated arm carries the staging prefix plus
    the turn spent reading SKILL.md, so it is the longer run and the one that hits a
    token ceiling first -- a truncated treated answer must not score as a considered
    one just because some earlier message in the run carried text."""
    if exit_code != 0:
        return f"exit {exit_code}"
    if stop_reason is not None and stop_reason not in COMPLETE:
        return f"stopped early: {stop_reason}"
    if not answered:
        return "the run ended without addressing the caller"
    return None


def _canonical(message: dict) -> str | None:
    provider, model = message.get("provider"), message.get("model")
    return f"{provider}/{model}" if provider and model else model


def _cost(usage: list[dict]) -> float | None:
    """``None`` rather than zero when nothing was billed.

    A local model costs no money and reports none, and a results file claiming a cost
    of exactly zero reads as a measurement rather than as an absence.
    """
    total = 0.0
    seen = False
    for entry in usage:
        cost = entry.get("cost")
        if isinstance(cost, dict) and isinstance(cost.get("total"), (int, float)):
            total += float(cost["total"])
            seen = True
    return total if seen and total else None
