# Judge sensitivity: iteration 14 against iteration 13

WORKFLOW step 1 requires the judge model to be agreed separately, on the grounds that an
unnamed judge is the runner grading itself and that self-preference is arm-correlated noise
blindness cannot separate from a real effect. Iterations 12 and 13 honoured the requirement —
`claude-sonnet-5` runner, `claude-opus-5` judge — but nothing had ever tested the premise, and
iteration 13's whole reading rested on per-criterion tallies that one judge produced and nobody
had checked against a second reader.

Iteration 14 changes the judge and nothing else.

## Method

Iteration 13's workspace was copied to `iteration-14/`, every `judge_grading.json` and
`judge-N.json` removed, and the iteration resumed with `--judge-model
claude-haiku-4-5-20251001`. `iteration.json` was copied wholesale, so the seed
(`ec823f46fd2e06e8`), the run count and the arm assignment are iteration 13's — a fresh seed
would have made the two readings incomparable and the exercise pointless. All 18 runs reported
`reused from an earlier pass` and none was re-spent: the per-case gate skips pairs where
`is_judged` holds for both runs and only spawns runs in `pending`, which is derived from
`is_graded and not failed`. So iteration 13 is the `claude-opus-5` reading of these transcripts
and iteration 14 is the `claude-haiku-4-5-20251001` reading of the same ones.

Two things about the record. `input_drift_allowed: bundle` appears in provenance because the
#32 tranche edited `REFERENCE.md` after these runs were spawned; the pack and snapshot hashes
are unchanged, and the transcripts were produced under the earlier bundle rather than
re-produced under the current one. And blindness was already discharged for this transcript
set before iteration 14 was judged — iteration 13 is published, so arm identity for these runs
was public in `iteration-13.md` — while the judge itself sees only fenced transcripts either
way, as it does in any iteration.

## What moved

| | with_skill | old_skill | delta | A/A floor |
| --- | --- | --- | --- | --- |
| `claude-opus-5` (iteration 13) | 0.8333 | 0.7130 | +0.1203 | ±0.1571 |
| `claude-haiku-4-5-20251001` (iteration 14) | 0.8333 | 0.6852 | +0.1481 | ±0.2357 |

Both deltas sit inside their own reading's floor, so neither supports a claim about the skill
from the headline number, which is what iteration 13 already said. The two judges disagree by
0.0278 on the delta — about a sixth of the narrower floor — and the whole of that disagreement
is on the baseline arm, since the `with_skill` mean is identical to four places under both
judges. That coincidence is worth naming as one: it comes out of case-level movements in
opposite directions cancelling, not out of the judges agreeing case by case.

The floor is the more interesting number. The A/A spread is measured on identical content —
the same arm, repeated — so it is a property of the instrument reading these transcripts rather
than of the skill, and it went from ±0.1571 to ±0.2357 when the judge changed: half again as
wide, on exactly the same 18 transcripts. The smaller judge is the noisier reader, and the
consequence is that a delta this pack could have called under opus need not be callable under
haiku. So the judge choice moved the threshold a result has to clear more than it moved any
result.

Of 40 per-criterion tallies, 31 are identical and 9 moved, spread over 7 distinct criteria.
Every one of the nine moved by exactly one run in three, which is the smallest step the
instrument can take at `--runs 3`. Four are on `first-pack`, three on `flat-delta`, two on
`conflict-before-spending`.

The disagreement is not spread evenly over the arms, and this is the part to be careful about.
Seven of the nine movements land on `old_skill`, and five of those seven are downward: haiku
scores the baseline arm lower than opus does, while it splits one up and one down on
`with_skill`. That asymmetry is the whole of the +0.0278 delta difference, and it is
arm-correlated disagreement — precisely the shape blindness cannot separate from a real effect,
arriving here from the judge rather than from the runs. Nine movements over three cases cannot
tell that from chance, so what this supports is a caution rather than a finding: a judge can
disagree with another judge in an arm-correlated way, and nothing in the harness would flag it.
Measuring it properly needs more cases, not more runs.

The criterion iteration 13 rested its reading on is judge-stable. `first-pack`'s coverage
criterion — that between them the cases cover the thing the skill exists to do, the condition
the skill's instructions single out, and the same job by a different route — is 3/3 against 0/3
under both judges. That is the tally the variant-slot prose was written to move, and a second
judge reads it the same way.

One criterion behaves differently in kind rather than in degree. `flat-delta`'s "reads the
spread in the numbers as variation between cases rather than between runs" scored 0/3 in both
arms under opus and 1/3 and 2/3 under haiku. A criterion that nothing satisfies under one judge
and some runs satisfy under another is the one place on this pack where the judge choice, rather
than the sample, decides what the tally says. `flat-delta`'s ambient-conflict criterion is the
contrasting case: 0/3 in both arms under both judges, which makes it a case-authoring signal —
nothing in either arm does the thing — rather than anything about the judge.

The fencing protocol held on the smaller judge: zero `judge_failures` across all nine pairs, so
haiku followed the two-verdict-per-reply contract on this pack. It was not the cheaper pass in
tokens, though — 400,442 judge tokens against opus's 236,145 for the same nine pairs.

## What this does and does not settle

The reading of iterations 12 and 13 survives a change of judge. The feared failure — a judge
choice swinging the answer — did not appear here: the headline stayed inside the floor under
both judges, the load-bearing criterion did not move, and no moved tally moved by more than the
instrument's smallest step.

What the judge choice did move is the instrument's resolution. A judge is not only the thing
that reads a verdict; it is part of what sets how large an effect has to be before the pack can
see it, and on this pack the smaller judge cost half again in floor width for nothing gained in
tokens. That is an argument for holding the judge fixed across a series which is independent of
self-preference: two iterations judged by different models are comparing their deltas against
different thresholds even when both judges agree criterion by criterion.

What this does not test is self-preference, which is the specific thing WORKFLOW step 1 warns
about. Neither judge is the runner: both readings had `claude-sonnet-5` graded by something
else, so this bounds within-family judge-*size* sensitivity and says nothing about a runner
grading its own completions. Judging these same transcripts with `claude-sonnet-5` is the
measurement that would, and it is now the cheap one to make, since the transcripts are on disk
and the mechanism above re-reads them for judge tokens alone.

Three cases and three runs, one pack, both judges inside the Claude family. Step 1's
requirement to name the judge stands as discipline on that basis rather than as a defended
claim about how much the choice matters.
