# Phase 2 findings

Runtime facts settled while building the adapters and the runner, against **Claude Code
2.1.223** on macOS. Sections 1 to 3 have captures or tests behind them; sections 4 and 5
come from running the assembled loop against the real runtime and watching what it did.

## 1. `--plugin-dir` is how a staged bundle reaches the run

Captures: `tests/fixtures/claude_p_plugin_dir_skill_loaded.json` and
`claude_p_plugin_dir_absent.json` — the same prompt, model and permission mode, differing
only in the flag. The staged skill asked for a literal token; the token reaches the
transcript in one arm and appears nowhere in the other.

The flag wants a plugin directory, which is a manifest plus a `skills/` collection, so the
bundle is staged at `<root>/skills/<name>` and the adapter writes
`<root>/.claude-plugin/plugin.json` beside it. The manifest goes outside the bundle
deliberately: under `acceptEdits` a run cannot write above its working directory, so the
skill it is measured on stays exactly as staged.

The plugin name and the staged directory name both come from the skill, never from the arm.
A run can see what it was given; it must not be able to see whether that is the current
skill or the snapshot it is being compared against.

## 2. The child needs `USER`, or it is silently unauthenticated

`claude auth status` reports `loggedIn: true` under a full environment and
`loggedIn: false` given only `PATH` and `HOME`. `SHELL` and `LOGNAME` make no difference;
`USER` alone restores it, because the CLI resolves its stored credentials by account name.

Without it every run fails identically, for a reason nothing in the response explains. The
adapter declares `USER` in its allowlist and a test asserts the child receives it. `doctor`
found this before any run did, which is the argument for `doctor` existing.

## 3. Redirect stdin, or every run waits three seconds first

`claude -p` with an open stdin waits for piped input before proceeding and warns on stderr.
The reported `duration_ms` excludes the wait, so the benchmark is not corrupted, but every
run pays it in wall clock. The adapter passes `stdin=DEVNULL`.

## 4. A run has to be told where to put its files

Only `outputs/` is collected, and `expected_files` are named relative to it. Told nothing,
runs write where they like: one baseline run wrote `RELEASE-2.3.0.md` into the working
directory, which the harness does not collect, so a run that did the work scored as having
produced nothing.

Every prompt now carries the same closing line naming `./outputs/`, appended identically in
both arms. Anything a run leaves outside `outputs/` is listed in `timing.json` as
`stray_files`, so a run that ignored the convention is distinguishable from a run that
produced nothing at all.

## 5. A null delta can mean the model never invoked the skill

The same case, the same skill, the same harness, run twice:

| Runner model | with_skill | without_skill | Delta |
| --- | --- | --- | --- |
| haiku | 0.33 | 0.33 | 0.00 |
| sonnet | 1.00 | 0.33 | +0.67 |

On haiku the skill was staged and advertised, and the answer ignored every instruction in
it. Skills load on the model's judgement, so a model that does not invoke one produces a
flat benchmark that reads exactly like a worthless skill.

Two consequences. `provenance.runner_model` is not decoration — a delta is only readable
next to the model that produced it. And the phase 5 calibration gate has to run on a model
that invokes skills, or it will fail for a reason that has nothing to do with the harness.

A flat delta has a second cause that looks identical from the outside, and section 6 is
about it: if the skill is already installed for the user, the baseline arm has it too. That
was not the cause here — the skill under test was a throwaway in a temporary directory,
installed nowhere — but nothing in the numbers distinguishes the two, which is the point.

## 6. The sandbox isolates writes, not the runtime's own configuration

`HOME` is inherited, so every run loads whatever the operator has at user level: skills,
agents, `CLAUDE.md`, settings, and any hooks those settings declare. Both arms get it
equally, so the delta survives contact with it — with one exception that matters. **A skill
installed for the user is in front of the baseline arm as well**, and the harness then
compares the skill with itself and reports no effect. `preflight` reports
`ambient_skill_conflict` when a skill of the target's name is installed, and `doctor` names
what is currently reaching a run.

`--bare` removes all of it — hooks, plugin sync, auto-memory, CLAUDE.md discovery — and is
supported by the adapter, but it never reads OAuth or the keychain, so it needs
`ANTHROPIC_API_KEY` in the environment. That is a real trade rather than an obvious
improvement, so it is the operator's to make: `doctor --bare` says whether the machine can
support it.

Neither mode is a container. A run can still read the wider filesystem through `Bash` and
can always reach the network, and under the inherited home that includes the operator's
credential files. The README says so plainly rather than implying containment.
