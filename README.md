# skill-eval

[![checks](https://github.com/georgeracu/skill-eval/actions/workflows/checks.yml/badge.svg)](https://github.com/georgeracu/skill-eval/actions/workflows/checks.yml)

An eval-driven improvement loop for agent skills. For each case in a skill's eval
pack it spawns the same task twice in isolated sandboxes — once with the skill
staged in, once without — grades both mechanically, has a blind judge grade what a
script cannot, and reports the difference.

**Documentation:** https://georgeracu.com/skill-eval/

## Install

As a Claude Code plugin, from the `georgeracu` marketplace that
[sdd-skills](https://github.com/georgeracu/sdd-skills) hosts:

```
claude plugin marketplace add georgeracu/sdd-skills
claude plugin install skill-eval@georgeracu
```

A checkout loads the same plugin for one session with no marketplace:

```
git clone https://github.com/georgeracu/skill-eval
claude --plugin-dir ./skill-eval
```

Python 3.10+ and the `claude` CLI are the only requirements; the harness is
stdlib-only, and `bin/skill-eval` reaches a session through the plugin's `bin/` with
no install step of its own. Installed this way the loop is driven conversationally:
ask for a skill to be evaluated and the operator prose in
[`skills/skill-eval/`](skills/skill-eval/) takes it from there — `SKILL.md` for the
loop and the gates, `WORKFLOW.md` for the procedure, `REFERENCE.md` for the artefact
schemas and the prompts as the harness sends them, `BEST_PRACTICES.md` for assertion
hygiene.

The CLI also installs from a checkout without the plugin:

```bash
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/skill-eval --help
```

## A first iteration

`fixtures/calibration/` ships a small formatting skill with a three-case eval pack
already written, so a first run needs no authoring at all:

```bash
skill-eval doctor
skill-eval iterate --skill fixtures/calibration/with-conventions/example-formatter \
  --model claude-sonnet-5 --runs 3
```

`doctor` checks the runtime before anything is spent. The iteration runs each case three
times an arm (`--runs 1` is the cheap taste, though one flaky attempt moves a single-run
mean on its own). The working files land in a workspace beside the skill:
`example-formatter-workspace/iteration-1/` holds `benchmark.json` and one folder per
case. The results land inside the skill, in `example-formatter/evals/results/`:
`iteration-1.md` is the human-readable rendering, and `iteration-1.json` holds the
numbers beside it. Expect a clearly positive pass-rate delta. A case whose with-skill
runs never loaded the skill is inconclusive and stays out of the delta, which a single
run makes more likely; the "Skill activation" table in `iteration-1.md` names such
cases. Pointed at `without-conventions/example-formatter`, the same skill stripped of
its conventions, the same command should report roughly nothing — that pairing is the
calibration described further down.

## What an iteration costs

Real model calls, spent through whatever account the runtime is signed into. From
this repository's own results (`iteration-11`: three cases, `--runs 3`,
`claude-sonnet-5` on both sides), a measured run averaged about 220,000 total
tokens, and an iteration is cases × runs × two arms of them — eighteen runs and
roughly 4M tokens — plus one judging call per run pair, whose spend is not yet part
of the committed record. Cost scales with the size of the tasks the cases set, so a
pack of small formatting tasks spends far less, and the tokens column mostly
measures turn count rather than skill size — see the limits below.

## The eval pack

`evals/evals.json` beside the skill names the cases. One case from the calibration
pack, its assertion lists trimmed to one entry each:

```json
{
  "id": 1,
  "slug": "heading-levels-and-wrapping",
  "prompt": "Tidy up release-notes.md before we publish it.",
  "expected_output": "The answer should normalise the heading hierarchy so nothing skips a level, wrap the prose without touching the code fence, and report each change against a filename and a line number.",
  "files": ["evals/files/release-notes.md"],
  "expected_files": ["release-notes.md"],
  "assertions": {
    "must_include": ["release-notes.md:"],
    "must_not_include": [{ "text": "### Version 2.4.0", "scope": "outputs" }]
  }
}
```

`prompt` and `files` are what both arms are given, `expected_output` is what the
blind judge grades against, and `assertions` are the mechanical half, matched as
substrings over the answer or, when scoped, over the files a run wrote. A first
pack needs no assertions at all — `expected_output` alone gives the judge something
to grade — and [`REFERENCE.md`](skills/skill-eval/REFERENCE.md) holds the full
schema.

Every installer that copies a skill also copies the `evals/` folder inside it. To keep
the pack out of installs, put it elsewhere, for example at `evals/<skill>/` beside
`skills/`, and pass `--pack evals/<skill>` to each command. Input files are then
relative to the pack, under `files/`, and results go to the pack's own `results/`.
[`REFERENCE.md`](skills/skill-eval/REFERENCE.md#a-pack-outside-the-skill) has the rules.

### Letting a run use the shell

Runs go through Claude Code under `--permission-mode acceptEdits`, which denies the
shell, so a case that needs the run to execute tests or call `git` cannot pass. An
optional top-level `runner_settings` field in `evals.json` names a Claude Code settings
file, relative to the pack directory and inside it, that every measured run receives
through `--settings`. The judge never receives it. For example,
`"runner_settings": "runner-settings.json"` beside `evals.json`, holding:

```json
{
  "permissions": {
    "allow": ["Bash(python3 -m unittest *)", "Bash(git *)"]
  },
  "sandbox": {
    "enabled": true,
    "autoAllowBashIfSandboxed": false,
    "allowUnsandboxedCommands": false,
    "failIfUnavailable": true
  }
}
```

Enable Claude Code's sandbox in the same file. An allowlisted command such as
`python3 -m unittest` runs code the agent wrote, so the allowlist alone bounds which
command starts and not what that code does. `sandbox.enabled` confines shell commands
to writing inside the working directory and a per-user temporary directory, and
routes their network traffic through a host allowlist. `autoAllowBashIfSandboxed`
defaults to `true`, which approves every sandboxed command, so set it to `false` to
keep `permissions.allow` as the list of commands a run may start. `allowUnsandboxedCommands: false` removes the retry outside
the sandbox, and `failIfUnavailable: true` stops the run rather than continuing
unsandboxed on a machine without Seatbelt or bubblewrap. Reads stay broad under the
sandbox, so a granted command can still read files outside the working directory.

The sandbox always denies writes to `.git/config` and `.git/hooks`, so `git init` fails
inside it, while `git add` and `git commit` in an existing repository work. In Claude
Code 2.1.318, `sandbox.excludedCommands` did not take `git init` out of the sandbox.
A case whose run must create a repository therefore needs
`"allowUnsandboxedCommands": true`. A command that the sandbox blocks is then retried
outside it, for any allowlisted command, so keep the allowlist short.

`validate` and `iterate` refuse a path outside the pack, a missing file and anything
that is not a JSON object, and `iterate` refuses before any run when the adapter cannot
pass the file on, which today is every adapter except `claude_code`. The results file
records the path and a content hash, and adds `+ runner settings` to `sandbox`, so two
iterations run under different permissions are visibly not comparable.

## The tool on itself

`skills/skill-eval/evals/` is `skill-eval`'s own eval pack, and
[`evals/results/`](skills/skill-eval/evals/results/) holds every iteration it has been put
through. Read the third: three cases, three runs an arm, `claude-sonnet-5` on both sides.

| Case | with_skill | without_skill |
| --- | --- | --- |
| `first-pack` | 1/3 | 0/3 |
| `flat-delta` | 1/3 | 1/3 |
| `conflict-before-spending` | 3/3 | 0/3 |

Pass rate 0.556 against 0.111. The baseline also came out slower and dearer on average,
81s and 270k tokens against 34s and 191k, which fits a run with no procedure to follow
spending turns working out what to do — but at three runs a case the spread on those two
columns is nearly as wide as the gap, so read them as a direction and not as a
measurement. The results file carries the standard deviations; this table does not.

Those are three different readings and the flat one counts as much as the other two.
`conflict-before-spending` is the skill earning its place: shown a preflight report naming
the same skill installed for the user, every skill run stopped and explained that the
baseline would be measured against itself, and no baseline run did, though each of them
did mention the conflict in passing. What separates the arms is knowing what the conflict
costs, not noticing it — and since no run in either arm had a shell to start an iteration
with, what is compared is what each said it would do rather than what it did.

`flat-delta` passes once in either arm, which by the loop's own reading means the
assertion is measuring the model rather than the skill and wants sharpening or dropping.
`first-pack` is where the loop found something in the skill: two of its three skill runs
asked for a shell they had not been given and proposed no cases at all, so the diff it
came back with — now in `SKILL.md` step 1 — says to report the missing preflight and go
on to the step that needs only the target skill. That edit is not itself measured yet;
`--baseline snapshot` against the version it replaced is what would test it.

## What the numbers are and are not

The limits below are the part worth reading, because they decide what the numbers mean.

**The tokens column measures turns, not the skill.** Every turn re-reads the cached
prefix, so input tokens come out at roughly turns times context size. A 417-byte
skill has been measured showing a 37,000-token difference, because its arm took two
more turns. That is a real cost — a skill that doubles the turn count is expensive —
but it is the cost of the behaviour the skill produced, not the cost of the skill.

**`claude_code`'s sandbox bounds writes, not reads and not the network.** Each run
gets a fresh working directory it cannot write above, but it can always reach the
internet, and it could read the wider filesystem were a shell ever opened to it. Cases
must not touch live external state; that remains a rule about how cases are written.
`pi` has no such bound: it has no permission model at all, so its `write` and `edit`
tools reach wherever the invoking user's account can, not only the working directory
a run was given.

**The runtime's own configuration is not isolated.** Runs inherit the operator's
home directory, so user-level skills, settings, hooks and instruction files reach
both arms. Both arms equally, so the delta survives — unless the skill under
evaluation is also installed for the user, in which case the baseline has it too and
the harness reports no effect for a skill that works. `skill-eval preflight` reports
that condition, and `iterate --bare` is the way through it: both arms run with no
user-level context reaching them, at the cost of an API key, because bare mode never reads
OAuth or the keychain. A bare iteration says so in its provenance, since its numbers are not
comparable with an inherited one's.

**A run gets no shell**, so the part of a skill that consists of running something is
not measured, only the judgement around it — by two different mechanisms. Under
`claude_code`, a run gets no shell unless the operator's own settings give it one:
`acceptEdits` approves file edits inside the sandbox and nothing else, and pre-approving
a tool by name is not the fix, since naming a tool in `--allowedTools` removes its path
check, which was measured once as a `Write` leaving its working directory. The qualifier
is the previous limit read forwards — a `permissions.allow` entry in the operator's own
settings reaches both arms, and neither `preflight` nor `doctor` reads those files to
tell you which it is. Under `pi` there is no settings file to lean on: pi has no
permission model, so every run instead passes `--exclude-tools bash` explicitly, the
only flag pi offers that denies a tool outright, and adds pi's read-only `grep`, `find`
and `ls` tools with `--tools +grep,+find,+ls`, since without them a run can open a file
only at a path it already knows. Either way, cases have to end in
something a run can produce with the tools it turns out to have, which is why
`skill-eval`'s own first case asks for an eval pack to be drafted rather than for an
iteration to be run.

**Blindness against the operator is procedural.** The harness does not record which
run held which arm until every verdict is written, and no path, prompt or artefact
names it. It is not a guarantee that the mapping cannot be inferred: token counts
are arm-correlated by construction, and the recorded seed determines the assignment.

**Numbers are not comparable across adapters, models or runtime versions**, which is
why every results file carries a provenance block naming all three.

**`claude_code` is calibrated.** Pointed at the fixture pair on `claude-sonnet-5` at three
runs an arm, the skill carrying the conventions scored 1.0 against its baseline's 0.709 for a
delta of +0.291, the stripped twin came in at -0.048, and the two were separated by 0.339 —
clear of all three thresholds, with no degraded runs and no failed judgings. One caveat worth
carrying: of the three cases, `frontmatter-tags` passes in every arm of both halves on this
model, so it contributes nothing and the effect rests on the other two, at 21/21 against 12/21
and 18/18 against 10/18.

**No other adapter is calibrated.** A `pi` adapter exists and works —
it stages the skill by naming it in the treated arm's prompt, since pi's own `--skill`
flag was measured adding nothing, and it runs with pi's context files, extensions, prompt
templates and skill discovery all switched off, plus `--exclude-tools bash` to deny the
shell outright and `--tools +grep,+find,+ls` so a run can list and search a directory.
Every run passes `--thinking minimal` rather than inheriting the operator's level. On an
Ollama model the level is a switch rather than a scale: every level reasons alike, and
`off` stops the reasoning only when the model's entry in pi's `models.json` has
`"thinkingLevelMap": {"off": "none"}`.
Its isolation of ambient context is stricter than `claude_code` manages
without an API key, but that claim is narrower than it sounds: pi has no permission model
at all, so unlike `claude_code`'s sandbox, nothing bounds what its `write` and `edit`
tools can reach beyond the working directory a run was given. What it has not done is
pass the calibration.
Against a local `qwen3.6:35b`, two runs of the fixture pair returned deltas of +0.161 and
+0.196 on a skill whose effect has to clear +0.20. The reason is resolution rather than
staging: the baseline arm carries no skill in either run and cannot have been touched by
anything between them, yet its score moved by 0.095, which is half the size of the gate.
The two gates that test the staging mechanism passed both times, at separations of 0.360
and 0.241, so the mechanism measures the content of a skill rather than the presence of
one. Read a local-runner delta smaller than about 0.1 as noise, and do not compare one
with a `claude_code` number. On pi 1.5.2 with `ornith-1.5:35b`, the stripped twin cleared
its ceiling in two of seven runs, one of them among the three after the change in #68; see
`docs/pi-1.5.2-calibration-findings.md`.

**Neither gate is optional.** The cases are proposed and signed off before anything is
written, and the improvement diff is proposed and applied by a human. A loop that wrote
its own cases would be marking its own homework, and one that applied its own diffs would
be tuning a skill against a handful of assertions nobody had read.

**Claude Code is the only calibrated runtime.** A second runtime is an adapter, not a
rewrite; the `pi` adapter described above is that second runtime, and it stays
experimental until it passes the calibration.

## Checking the instrument

`fixtures/calibration/` holds a skill and its stripped twin. Both are named
`example-formatter` and differ only in the directory above them: one body carries four
formatting conventions and the other carries none, and the name, the eval pack, the
inputs and the frontmatter description are identical, because all of them reach the
run. Pointed at the first, the harness should report a clearly positive delta; pointed
at the second, nothing. A flat delta on the first means the harness is wrong rather
than the skill, and everything it has measured is unreadable. It spends real model
calls, so it is run deliberately rather than as part of the suite:

```bash
SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s
```

`SKILL_EVAL_CALIBRATION_ADAPTER` points it at a runtime other than the default, and
`SKILL_EVAL_CALIBRATION_JUDGE_ADAPTER` with `SKILL_EVAL_CALIBRATION_JUDGE_MODEL` hold the
judge somewhere else while the runner changes, which is what lets a weak runner be graded
by something good enough to grade it. The adapter is part of the instrument, so a
calibration that never ran on a runtime licenses nothing about it.

The model is named rather than inherited, and the choice matters: a model that declines
to load a skill produces a flat benchmark that looks exactly like a worthless skill.

`--runs N` runs each arm N times per case, which is what separates a real effect from one
flaky run, at N times the tokens. The calibration needs it: a single case whose baseline
scored 3/6, 3/6 and 1/6 on identical input moved a three-case mean by a sixth on its own.

## Maintainer

[George Racu](https://github.com/georgeracu) maintains skill-eval. `CONTRIBUTING.md` says
what a pull request needs, and `CODE_OF_CONDUCT.md` says how to behave here.

## Licence

MIT. See `LICENSE`.
