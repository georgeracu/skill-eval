"""Claude Code, invoked headless as ``claude -p``.

Four runtime facts shape this adapter and each was measured rather than assumed.
The permission mode is ``acceptEdits`` and ``Write`` is never pre-approved through
``--allowedTools``, because naming a tool there removes its path check and a run
escaped its working directory. ``--model`` is always passed, because a run without
it inherits the ambient session model. Input tokens are the sum of three fields,
because ``input_tokens`` alone is the uncached remainder and a skill's whole cost
is cached input -- reading it alone would report no cost difference between the
arms, which is the one number the benchmark exists to produce. And the child needs
``USER``, because the CLI resolves stored credentials by account name and reports
itself logged out without it.

The staged bundle reaches the run through ``--plugin-dir``, which loads a plugin
directory for one session without installing anything. That directory needs a
manifest and a ``skills/`` collection, so the adapter writes the manifest beside
the staged bundle rather than inside it: under ``acceptEdits`` the run cannot write
above its working directory, so the skill it is measured on stays as staged.

**The sandbox does not isolate the runtime's own configuration.** ``HOME`` is
inherited, so user-level skills, plugins, hooks and CLAUDE.md reach both arms. Both
arms equally, so the delta survives -- unless the skill under evaluation is itself
installed at user level, in which case the baseline has it too and the delta goes
to zero for a reason that reads exactly like a worthless skill. ``--bare`` removes
all of it, but it also stops the runtime reading OAuth credentials and the keychain,
so it needs an API key in the environment. That is a trade the operator makes:
``doctor`` names what is currently reaching a run either way.
"""

import json
import os
import re
import subprocess
import uuid
from dataclasses import replace
from pathlib import Path

from .. import workspace
from . import AdapterError, Check, Health, RunResult, RunSpec, allowlisted_env
from ._shared import as_int as _int
from ._shared import as_text as _text
from ._shared import binary_check, probe, read_version, version_check
from ._shared import capture as _shared_capture

BINARY = "claude"
PERMISSION_MODE = "acceptEdits"
OUTPUT_FORMAT = "json"
MANIFEST = Path(".claude-plugin") / "plugin.json"
SESSIONS = Path(".claude") / "projects"
BASE_DIRECTORY = re.compile(r"Base directory for this skill: (\S+)")

ENV_NAMES = (
    "USER",
    "SHELL",
    "ANTHROPIC_API_KEY",
    "ANTHROPIC_AUTH_TOKEN",
    "ANTHROPIC_BASE_URL",
    "CLAUDE_CODE_USE_BEDROCK",
    "CLAUDE_CODE_USE_VERTEX",
    "AWS_REGION",
    "CLOUD_ML_REGION",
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
"""Named one at a time rather than matched by prefix.

``ANTHROPIC_*`` and ``CLAUDE_CODE_*`` both carry variables that rebind the model or
cap the output -- ``ANTHROPIC_DEFAULT_SONNET_MODEL`` alone can make ``--model
sonnet`` resolve to something else entirely. Passing the family through would put
the runner model back in the environment, which is what always passing ``--model``
exists to prevent. ``USER`` is here because credentials are resolved by account
name; the CA variables because a TLS-intercepting proxy is useless without them.
"""

AUTH_METHODS = ("claude.ai", "console", "apiKey", "bedrock", "vertex", "foundry")
COMPLETE = ("end_turn", "stop_sequence", "tool_use")

REQUIRED_FIELDS = ("result", "duration_ms", "usage", "modelUsage", "permission_denials")
INPUT_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")

AMBIENT = (
    ("skills", Path(".claude") / "skills"),
    ("agents", Path(".claude") / "agents"),
    ("instruction files", Path(".claude") / "CLAUDE.md"),
    ("settings", Path(".claude") / "settings.json"),
)


class ClaudeCodeAdapter:
    name = "claude_code"
    supports_bare = True
    supports_settings = True

    def __init__(self, binary: str = BINARY, bare: bool = False):
        self.binary = binary
        self.bare = bare

    @property
    def sandbox(self) -> str:
        """What the provenance block records, which has to separate the two modes.

        A bare iteration and an inherited one are not comparable: the first ran against
        nothing but the staged bundle, the second against whatever the operator has
        installed. Two results files claiming the same sandbox would invite exactly the
        comparison the provenance block exists to refuse.
        """
        return f"tmpdir + {PERMISSION_MODE}" + (" + bare" if self.bare else "")

    def version(self) -> str | None:
        return read_version(self.binary, ENV_NAMES)

    def argv(self, spec: RunSpec, session_id: str | None = None) -> list[str]:
        argv = [
            self.binary,
            "-p",
            spec.prompt,
            "--model",
            spec.model,
            "--output-format",
            OUTPUT_FORMAT,
            "--permission-mode",
            PERMISSION_MODE,
        ]
        if self.bare:
            argv.append("--bare")
        if session_id is not None:
            argv += ["--session-id", session_id]
        if spec.skill_root is not None:
            argv += ["--plugin-dir", str(spec.skill_root)]
        if spec.settings is not None:
            argv += ["--settings", str(spec.settings)]
        if spec.json_schema is not None:
            argv += ["--json-schema", json.dumps(spec.json_schema, separators=(",", ":"))]
        return argv

    def run(self, spec: RunSpec) -> RunResult:
        if spec.skill_root is not None:
            _write_plugin_manifest(spec)
        session_id = str(uuid.uuid4())
        try:
            completed = subprocess.run(
                self.argv(spec, session_id),
                cwd=spec.cwd,
                env=allowlisted_env(ENV_NAMES),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=spec.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired as expired:
            return RunResult(
                diagnostics=_text(expired.stdout),
                stderr=_text(expired.stderr),
                failure=f"timed out after {spec.timeout_seconds:g}s",
                session_id=session_id,
            )
        except FileNotFoundError as exc:
            raise AdapterError(f"{self.binary} is not on PATH; run skill-eval doctor") from exc

        payload = _payload(completed.stdout)
        if payload is None:
            reason = (
                f"exit {completed.returncode}"
                if completed.returncode != 0
                else "response was not a result envelope"
            )
            return RunResult(
                diagnostics=completed.stdout,
                stderr=completed.stderr,
                exit_code=completed.returncode,
                failure=reason,
                session_id=session_id,
            )
        result = self.parse(payload, completed.returncode, stderr=completed.stderr)
        return replace(result, session_id=session_id)

    def activated(self, session_id: str, skill_name: str) -> bool | None:
        """Whether the run loaded the staged skill, or None when its session is not on
        disk. The runtime saves each session under ``HOME``, which the run inherits."""
        found = list((Path.home() / SESSIONS).glob(f"*/{session_id}.jsonl"))
        return session_activated(found[0], skill_name) if len(found) == 1 else None

    @classmethod
    def parse(cls, payload: dict, exit_code: int = 0, stderr: str = "") -> RunResult:
        usage = payload.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        model, canonical = _model(payload.get("modelUsage"))
        denials = payload.get("permission_denials")
        denials = denials if isinstance(denials, list) else []
        stop_reason = payload.get("stop_reason")
        structured = payload.get("structured_output")
        # The runtime validates ``structured_output`` against the schema; ``result``
        # is only its serialisation, so the validated object is the better source.
        if isinstance(structured, dict):
            text = json.dumps(structured)
        else:
            text = _text(payload.get("result"))
        return RunResult(
            text=text,
            stderr=stderr,
            duration_ms=_int(payload.get("duration_ms")),
            duration_api_ms=_int(payload.get("duration_api_ms")),
            input_tokens=sum(_int(usage.get(field)) for field in INPUT_FIELDS),
            output_tokens=_int(usage.get("output_tokens")),
            model=model,
            model_canonical=canonical,
            cost_usd=payload.get("total_cost_usd"),
            permission_denials=denials,
            exit_code=exit_code,
            stop_reason=stop_reason,
            subtype=payload.get("subtype"),
            num_turns=_int(payload.get("num_turns")),
            failure=_failure(payload, exit_code, denials, stop_reason),
            raw=payload,
        )

    def check(self, model: str | None = None) -> Health:
        checks = [binary_check(self.binary)]
        if not checks[0].ok:
            return Health(adapter=self.name, checks=checks)
        checks.append(version_check(self.version()))
        checks.append(self._auth_check())
        checks.append(self._ambient_check())
        if model:
            checks.append(self._probe_check(model))
        return Health(adapter=self.name, checks=checks)

    def _auth_check(self) -> Check:
        """Reads whether the CLI is authenticated and nothing about who as.

        ``claude auth status`` also reports the account email, organisation name and
        organisation id, so the payload is read for two known fields and the method
        is matched against a known set rather than echoed.
        """
        if self.bare:
            key = "ANTHROPIC_API_KEY" in os.environ or "ANTHROPIC_AUTH_TOKEN" in os.environ
            detail = "bare mode uses the API key in the environment" if key else (
                "bare mode never reads OAuth or the keychain, and no API key is set"
            )
            return Check("authentication", key, detail)

        completed = self._capture([self.binary, "auth", "status"], timeout=30)
        if completed is None:
            return Check("authentication", False, "could not run auth status")
        try:
            status = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return Check("authentication", False, "auth status was not JSON")
        if not isinstance(status, dict) or not status.get("loggedIn"):
            return Check("authentication", False, "not logged in")
        method = status.get("authMethod")
        named = method if method in AUTH_METHODS else "an unrecognised method"
        return Check("authentication", True, f"logged in via {named}")

    def _ambient_check(self) -> Check:
        """Name the user-level context that reaches every run.

        It reaches both arms, so it does not by itself bias the delta -- but if the
        skill under evaluation is installed at user level, the baseline arm has it
        too and the measurement quietly becomes a comparison of the skill with
        itself. Counts only: what is installed is the operator's business.
        """
        if self.bare:
            return Check("ambient context", True, "isolated by --bare")
        home = Path.home()
        present = []
        for label, relative in AMBIENT:
            path = home / relative
            if path.is_dir():
                count = len([entry for entry in path.iterdir() if not entry.name.startswith(".")])
                if count:
                    present.append(f"{count} user {label}")
            elif path.is_file():
                present.append(f"user {label}")
        if not present:
            return Check("ambient context", True, "nothing user-level to inherit")
        found = ", ".join(present)
        return Check(
            "ambient context",
            True,
            f"{found} reach both arms; --bare removes them but needs an API key",
        )

    def _probe_check(self, model: str) -> Check:
        """Spends one very small run to confirm the fields the harness reads exist."""
        result = probe(self.run, model, timeout=180)
        if not result.ok:
            return Check("structured output", False, result.failure or "probe failed")
        missing = [field for field in REQUIRED_FIELDS if field not in result.raw]
        if missing:
            return Check("structured output", False, f"missing {', '.join(missing)}")
        return Check("structured output", True, f"all fields present, model {result.model}")

    def _capture(self, argv: list[str], timeout: float):
        return _shared_capture(argv, ENV_NAMES, timeout)


def _payload(stdout: str) -> dict | None:
    try:
        parsed = json.loads(stdout)
    except json.JSONDecodeError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _failure(payload: dict, exit_code: int, denials: list, stop_reason) -> str | None:
    """What the envelope alone establishes.

    Denials are recorded here and judged in the runner. A denial says a run may have
    been stopped from doing its work, not that it was: a run that was refused a tool,
    worked around it and delivered what the case asked for happened, and the runner is
    the only place that knows what the case asked for.
    """
    if exit_code != 0:
        return f"exit {exit_code}"
    if payload.get("is_error"):
        return f"runtime error: {payload.get('subtype') or 'unknown'}"
    if stop_reason is not None and stop_reason not in COMPLETE:
        return f"stopped early: {stop_reason}"
    return None


def _model(model_usage) -> tuple[str | None, str | None]:
    """Pick the model that did the work, not whichever key came first.

    A run can bill more than one model -- a small side model for a sub-task shows up
    in ``modelUsage`` beside the one that answered -- and provenance naming the wrong
    one makes the delta unreadable, since a delta is only readable next to the model
    that produced it.
    """
    if not isinstance(model_usage, dict) or not model_usage:
        return None, None
    resolved = max(
        model_usage,
        key=lambda key: _int((model_usage[key] or {}).get("outputTokens")),
    )
    entry = model_usage.get(resolved)
    canonical = entry.get("canonicalModel") if isinstance(entry, dict) else None
    return resolved, canonical


def _write_plugin_manifest(spec: RunSpec) -> Path:
    """The manifest says the skill's name and its own version and nothing else.

    A run can read the plugin it was handed -- one named its directory unprompted --
    so a description saying the skill is under evaluation would tell exactly one arm
    it was being measured, and a run that knows it is being watched is not the run
    the benchmark is about.
    """
    if spec.skill_dir is None or spec.skill_dir.parent.name != workspace.BUNDLE_COLLECTION:
        raise AdapterError(
            f"--plugin-dir needs the bundle staged at "
            f"<root>/{workspace.BUNDLE_COLLECTION}/<name>, got {spec.skill_dir}"
        )
    path = spec.skill_root / MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"name": spec.skill_dir.name, "version": "0.0.0"}, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def session_activated(path: Path, skill_name: str) -> bool | None:
    """Whether a session loaded the skill staged as ``skill_name``.

    True for a skill load whose base directory is the staged copy, or a successful
    Read of its ``SKILL.md``. A call by any other name that resolved to the staged
    copy counts, and one that failed or loaded something else does not. The staged
    path is derived from the session's own working directory, so a run with nothing
    staged is checked against the path it would have had and reads False.

    The base directory is read only from the runtime's own meta messages, so a model
    that writes the path in its reply does not count as having loaded the skill.

    Paths are compared from the sandbox's own temporary directory down, whose name is
    unique to the run. Resolving them instead would depend on the host: on macOS the
    session records the working directory through the symlink's target and the skill
    through the symlink, so the two paths start differently.
    """
    staged = None
    reads = set()
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        if staged is None and isinstance(event.get("cwd"), str):
            root = Path(event["cwd"]).parent.name
            staged = (root, workspace.BUNDLE_ROOT, workspace.BUNDLE_COLLECTION, skill_name)
        if staged is None:
            continue
        message = event.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for block in content if isinstance(content, list) else ():
            if not isinstance(block, dict):
                continue
            kind = block.get("type")
            if kind == "text" and event.get("type") == "user" and event.get("isMeta"):
                text = block.get("text")
                if isinstance(text, str) and any(
                    Path(found).parts[-4:] == staged for found in BASE_DIRECTORY.findall(text)
                ):
                    return True
            elif kind == "tool_use" and block.get("name") == "Read":
                target = (block.get("input") or {}).get("file_path")
                if isinstance(target, str) and Path(target).parts[-5:] == (*staged, "SKILL.md"):
                    reads.add(block.get("id"))
            elif (
                kind == "tool_result"
                and block.get("tool_use_id") in reads
                and not block.get("is_error")
            ):
                return True
    return None if staged is None else False
