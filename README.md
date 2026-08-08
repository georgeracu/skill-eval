# skill-eval-agent

[![checks](https://github.com/bareword/skill-eval-agent/actions/workflows/checks.yml/badge.svg)](https://github.com/bareword/skill-eval-agent/actions/workflows/checks.yml)

An eval-driven improvement loop for agent skills. For each case in a skill's eval
pack it spawns the same task twice in isolated sandboxes — once with the skill
staged in, once without — grades both mechanically, has a blind judge grade what a
script cannot, and reports the difference.

## Install

It ships as a Claude Code plugin, and the repository is its own marketplace:

```
/plugin marketplace add ./skill-eval-agent
/plugin install skill-eval@bareword
```

Then ask for a skill to be evaluated. Python 3.10+ and the `claude` CLI are the only
requirements; the harness is stdlib-only and `bin/skill-eval` reaches a session through the
plugin's `bin/` with no install step of its own.

The operator prose lives in [`skills/skill-eval/`](skills/skill-eval/): `SKILL.md` for the
loop and the gates, `WORKFLOW.md` for the procedure, `REFERENCE.md` for the artefact schemas
and the prompts as the harness sends them, `BEST_PRACTICES.md` for assertion hygiene.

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

**The sandbox bounds writes, not reads and not the network.** Each run gets a fresh
working directory it cannot write above, but it can always reach the internet, and it
could read the wider filesystem were a shell ever opened to it. Cases must not touch live
external state; that remains a rule about how cases are written.

**The runtime's own configuration is not isolated.** Runs inherit the operator's
home directory, so user-level skills, settings, hooks and instruction files reach
both arms. Both arms equally, so the delta survives — unless the skill under
evaluation is also installed for the user, in which case the baseline has it too and
the harness reports no effect for a skill that works. `skill-eval preflight` reports
that condition, and `iterate --bare` is the way through it: both arms run with no
user-level context reaching them, at the cost of an API key, because bare mode never reads
OAuth or the keychain. A bare iteration says so in its provenance, since its numbers are not
comparable with an inherited one's.

**A run gets no shell unless the operator's own settings give it one**, so the part of a
skill that consists of running something is not measured, only the judgement around it.
`acceptEdits` approves file edits inside the sandbox and nothing else, and pre-approving
a tool by name is not the fix: naming a tool in `--allowedTools` removes its path check,
which was measured once as a `Write` leaving its working directory. The qualifier is the
previous limit read forwards — a `permissions.allow` entry in the operator's own settings
reaches both arms, and neither `preflight` nor `doctor` reads those files to tell you
which it is. Either way, cases have to end in something a run can produce with the tools
it turns out to have, which is why `skill-eval`'s own first case asks for an eval pack to
be drafted rather than for an iteration to be run.

**Blindness against the operator is procedural.** The harness does not record which
run held which arm until every verdict is written, and no path, prompt or artefact
names it. It is not a guarantee that the mapping cannot be inferred: token counts
are arm-correlated by construction, and the recorded seed determines the assignment.

**Numbers are not comparable across adapters, models or runtime versions**, which is
why every results file carries a provenance block naming all three.

**Neither gate is optional.** The cases are proposed and signed off before anything is
written, and the improvement diff is proposed and applied by a human. A loop that wrote
its own cases would be marking its own homework, and one that applied its own diffs would
be tuning a skill against a handful of assertions nobody had read.

**Claude Code only at v1.** A second runtime is an adapter, not a rewrite, but no
second adapter exists yet.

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

The model is named rather than inherited, and the choice matters: a model that declines
to load a skill produces a flat benchmark that looks exactly like a worthless skill.

`--runs N` runs each arm N times per case, which is what separates a real effect from one
flaky run, at N times the tokens. The calibration needs it: a single case whose baseline
scored 3/6, 3/6 and 1/6 on identical input moved a three-case mean by a sixth on its own.

## Licence

MIT. See `LICENSE`.
