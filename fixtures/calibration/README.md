# Calibration fixtures

`with-conventions/example-formatter` and `without-conventions/example-formatter` are a
skill and its stripped twin. They carry the same name, the same eval pack, the same
input files and the same frontmatter description; one carries four formatting
conventions in its body and the other carries none, so the only thing that differs
between the two measurements is whether the conventions reached the model. The
description is identical rather than merely similar because it is the trigger: a
weaker one on the twin would make a flat result mean "never invoked" as easily as "an
empty bundle earns nothing", and those are the two readings the pair exists to
separate.

The name is identical, and the halves are told apart by the directory above the skill,
because the staged directory name reaches the generated plugin manifest and a run can
read it. A bundle called `-bare` holding three lines is a cue to the one arm that
matters most here -- the twin with its skill in front of it -- that it has been handed
a deliberately emptied skill.

The description and the twin's body are both pinned to literals by the guards rather
than pattern-checked. Two guards have already been defeated by paraphrase: one looked
for the conventions' wording and passed their subject, and its replacement looked for
their subject and would pass a paraphrase of that. A fixture has no reason to drift,
so there is nothing to lose by pinning it.

Neither is an example of a skill worth writing, and neither says anything about the
harness in its own body. Text stating that a bundle is under evaluation reaches
exactly one arm of the comparison, and from there the transcript, and from there the
blind judge.

They exist to answer one question about the harness: pointed at a skill whose effect
is known in advance, does it report that effect? A clearly positive delta on the
first and a flat one on the second is the instrument reading true. A flat delta on
the first means the harness is wrong, and everything it has measured so far is
unreadable.

The prompts state the request and not the fix, so the specifics live in the
conventions and nowhere else: a case that names the defect hands the baseline arm the
transformation being measured, and the pair reads flat for a reason that has nothing
to do with the harness. Wrapping is the one convention no assertion covers, since the
grader matches text within a line and cannot measure the length of one; it reaches
the numbers through the judge.

The `table-left-alone` prompt also names the twin's workflow: read the file, save it
under the same name and say what changed. Those steps are not conventions, but on a
weak model they are worth something on their own. On pi 1.5.2 with `ornith-1.5:35b`,
baselines given only "Format comparison-table.md." invented a different table without
reading the file, or saved nothing, while the twin's runs read the file and kept its
name, and the twin cleared its ceiling in one run of four (#68). Naming the steps in
the prompt gives them to every arm, so the twin's body carries no instruction its
baseline lacks.

The run costs real model calls, so it is a command run deliberately rather than part
of the suite:

```bash
SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s
```

Each arm runs each case three times, which is thirty-six runs and eighteen judging
calls. It is not a comfort setting. At one run per arm the stripped twin measured
+0.111, +0.103, 0.000 and +0.167 across four attempts, the last of them a single case
whose baseline scored 3/6, 3/6 and then 1/6 on identical input -- a sixth of the mean
moving on one draw, which is larger than the effect the ceiling exists to bound.
`SKILL_EVAL_CALIBRATION_RUNS` lowers it for a cheap smoke test and makes the twin
unreadable while it is lowered.

Set `SKILL_EVAL_CALIBRATION_OUT` to keep the summary somewhere durable; without it
the run leaves its workspaces and `calibration.json` in pytest's temporary directory,
which is reaped after a few runs.

The model matters. A model that declines to load a skill produces a flat benchmark
that looks exactly like a worthless skill, which was measured in phase 2 and is why
`provenance.runner_model` records what actually ran. Calibrate on a model that
invokes skills reliably.
