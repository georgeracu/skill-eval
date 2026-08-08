"""Claude Code, invoked headless as ``claude -p``.

Three runtime facts shape this adapter and each was measured rather than assumed.
The permission mode is ``acceptEdits`` and ``Write`` is never pre-approved through
``--allowedTools``, because naming a tool there removes its path check and a run
escaped its working directory. ``--model`` is always passed, because a run without
it inherits the ambient session model. Input tokens are the sum of three fields,
because ``input_tokens`` alone is the uncached remainder and a skill's whole cost
is cached input -- reading it alone would report no cost difference between the
arms, which is the one number the benchmark exists to produce.

The staged bundle reaches the run through ``--plugin-dir``, which loads a plugin
directory for one session without installing anything. That directory needs a
manifest and a ``skills/`` collection, so the adapter writes the manifest beside
the staged bundle rather than inside it: under ``acceptEdits`` the run cannot write
above its working directory, so the skill it is measured on stays as staged.
"""

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import AdapterError, Check, Health, RunResult, RunSpec, allowlisted_env

BINARY = "claude"
PERMISSION_MODE = "acceptEdits"
OUTPUT_FORMAT = "json"
SKILLS_DIR = "skills"
MANIFEST = Path(".claude-plugin") / "plugin.json"
PROBE_PROMPT = "Reply with exactly the word: pong"

ENV_NAMES = (
    "USER",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "NO_PROXY",
    "http_proxy",
    "https_proxy",
    "no_proxy",
)
ENV_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_")
"""``USER`` is in there because the CLI resolves its stored credentials by account
name: given only PATH and HOME it reports itself logged out, and every run then
fails identically and for a reason nothing in the response explains."""

REQUIRED_FIELDS = ("result", "duration_ms", "usage", "modelUsage", "permission_denials")
INPUT_FIELDS = ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens")


class ClaudeCodeAdapter:
    name = "claude_code"

    def __init__(self, binary: str = BINARY):
        self.binary = binary

    def argv(self, spec: RunSpec) -> list[str]:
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
        if spec.skill_root is not None:
            argv += ["--plugin-dir", str(spec.skill_root)]
        return argv

    def run(self, spec: RunSpec) -> RunResult:
        if spec.skill_root is not None:
            _write_plugin_manifest(spec)
        try:
            completed = subprocess.run(
                self.argv(spec),
                cwd=spec.cwd,
                env=allowlisted_env(ENV_NAMES, ENV_PREFIXES),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=spec.timeout_seconds,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return RunResult(
                duration_ms=int(spec.timeout_seconds * 1000),
                failure=f"timed out after {spec.timeout_seconds:g}s",
            )
        except FileNotFoundError as exc:
            raise _missing_binary(self.binary) from exc

        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return RunResult(
                text=completed.stdout,
                exit_code=completed.returncode,
                failure=f"response was not JSON (exit {completed.returncode})",
            )
        if not isinstance(payload, dict):
            return RunResult(
                exit_code=completed.returncode,
                failure="response was not a result envelope",
            )
        return self.parse(payload, completed.returncode)

    @classmethod
    def parse(cls, payload: dict, exit_code: int = 0) -> RunResult:
        usage = payload.get("usage") or {}
        model_usage = payload.get("modelUsage") or {}
        model = next(iter(model_usage), None)
        denials = payload.get("permission_denials") or []
        return RunResult(
            text=payload.get("result") or "",
            duration_ms=int(payload.get("duration_ms") or 0),
            input_tokens=sum(int(usage.get(field) or 0) for field in INPUT_FIELDS),
            output_tokens=int(usage.get("output_tokens") or 0),
            model=model,
            model_canonical=(model_usage.get(model) or {}).get("canonicalModel"),
            cost_usd=payload.get("total_cost_usd"),
            permission_denials=denials,
            exit_code=exit_code,
            failure=_failure(payload, exit_code, denials),
            raw=payload,
        )

    def check(self, model: str | None = None) -> Health:
        checks = [self._binary_check()]
        if not checks[0].ok:
            return Health(adapter=self.name, checks=checks)
        checks.append(self._version_check())
        checks.append(self._auth_check())
        if model:
            checks.append(self._probe_check(model))
        return Health(adapter=self.name, checks=checks)

    def _binary_check(self) -> Check:
        found = shutil.which(self.binary)
        return Check("binary", found is not None, found or f"{self.binary} is not on PATH")

    def _version_check(self) -> Check:
        completed = self._capture([self.binary, "--version"], timeout=30)
        if completed is None or completed.returncode != 0:
            return Check("version", False, "could not read the version")
        return Check("version", True, completed.stdout.strip())

    def _auth_check(self) -> Check:
        """Reads whether the CLI is authenticated and nothing about who as.

        ``claude auth status`` also reports the account email, organisation name
        and organisation id. Doctor output gets pasted into issues, so none of that
        is read, let alone printed.
        """
        completed = self._capture([self.binary, "auth", "status"], timeout=30)
        if completed is None:
            return Check("authentication", False, "could not run auth status")
        try:
            status = json.loads(completed.stdout)
        except json.JSONDecodeError:
            return Check("authentication", False, "auth status was not JSON")
        if not status.get("loggedIn"):
            return Check("authentication", False, "not logged in")
        return Check("authentication", True, f"logged in via {status.get('authMethod', 'unknown')}")

    def _probe_check(self, model: str) -> Check:
        """Spends one very small run to confirm the fields the harness reads exist."""
        with tempfile.TemporaryDirectory(prefix="skill-eval-doctor-") as directory:
            spec = RunSpec(
                prompt=PROBE_PROMPT, cwd=Path(directory), model=model, timeout_seconds=180
            )
            result = self.run(spec)
        if not result.ok:
            return Check("structured output", False, result.failure or "probe failed")
        missing = [field for field in REQUIRED_FIELDS if field not in result.raw]
        if missing:
            return Check("structured output", False, f"missing {', '.join(missing)}")
        return Check("structured output", True, f"all fields present, model {result.model}")

    def _capture(self, argv: list[str], timeout: float):
        try:
            return subprocess.run(
                argv,
                env=allowlisted_env(ENV_NAMES, ENV_PREFIXES),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None


def _failure(payload: dict, exit_code: int, denials: list) -> str | None:
    if exit_code != 0:
        return f"exit {exit_code}"
    if payload.get("is_error"):
        return f"runtime error: {payload.get('subtype') or 'unknown'}"
    if denials:
        tools = sorted({denial.get("tool_name", "unknown") for denial in denials})
        return f"permission denied: {', '.join(tools)}"
    return None


def _write_plugin_manifest(spec: RunSpec) -> Path:
    """The manifest says the skill's name and its own version and nothing else.

    A run can read the plugin it was handed -- one named its directory unprompted --
    so a description saying the skill is under evaluation would tell exactly one arm
    it was being measured, and a run that knows it is being watched is not the run
    the benchmark is about.
    """
    if spec.skill_dir is None or spec.skill_dir.parent.name != SKILLS_DIR:
        raise _bad_layout(spec)
    path = spec.skill_root / MANIFEST
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"name": spec.skill_dir.name, "version": "0.0.0"}, indent=2) + "\n",
        encoding="utf-8",
    )
    return path


def _missing_binary(binary: str) -> AdapterError:
    return AdapterError(f"{binary} is not on PATH; run skill-eval doctor")


def _bad_layout(spec: RunSpec) -> AdapterError:
    return AdapterError(
        f"--plugin-dir needs the bundle staged at <root>/{SKILLS_DIR}/<name>, "
        f"got {spec.skill_dir}"
    )
