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
