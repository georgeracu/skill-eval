# Judge sensitivity: iteration 14 against iteration 13

WORKFLOW step 1 requires the judge model to be agreed separately, on the grounds that an
unnamed judge is the runner grading itself and that self-preference is arm-correlated noise
blindness cannot separate from a real effect. Iterations 12 and 13 honoured the requirement —
`claude-sonnet-5` runner, `claude-opus-5` judge — but nothing had ever tested the premise, and
iteration 13's whole reading rested on per-criterion tallies that one judge produced and nobody
had checked against a second reader.

Iteration 14 re-reads iteration 13's transcripts with a smaller judge.

## Method

Iteration 13's workspace was copied to `iteration-14/`, every `judge_grading.json` and
`judge-N.json` removed, and the iteration resumed with `--judge-model
claude-haiku-4-5-20251001`. `iteration.json` was copied wholesale, so the seed
(`ec823f46fd2e06e8`), the run count and the arm assignment are iteration 13's — a fresh seed
would have made the two readings incomparable and the exercise pointless. All 18 runs took the
reuse branch at `iterate.py:489`, which is taken when `is_graded(run_dir) and not
benchmark.failed(run_dir)`; `pending` is that condition's negation and was empty, so no run was
re-spawned and the transcripts are byte-identical between the two workspaces.

The runner side genuinely did not move, but "only the judge changed" would overstate it. Three
things in the published provenance differ besides the judge: `runtime_version` 2.1.251 to
2.1.263, because the judging pass ran months later on an upgraded Claude Code; `parallel` 3 to
1, which bears on `time_seconds` and on nothing else here, since judge calls never parallelise;
and `input_drift_allowed` none to `bundle`, because the #32 tranche edited `REFERENCE.md` after
these runs were spawned. The pack and snapshot hashes are unchanged, and the transcripts were
produced under the earlier bundle rather than re-produced under the current one.

Blindness was already discharged for this transcript set before iteration 14 was judged —
iteration 13 is published, so arm identity for these runs was public in `iteration-13.md` —
while the judge itself sees only fenced transcripts either way, as it does in any iteration.

## What moved

| | with_skill | old_skill | delta | largest within-arm spread |
| --- | --- | --- | --- | --- |
| `claude-opus-5` (iteration 13) | 0.8333 | 0.7130 | +0.1203 | ±0.1571 |
| `claude-haiku-4-5-20251001` (iteration 14) | 0.8333 | 0.6852 | +0.1481 | ±0.2357 |

The last column is not an A/A floor and is not labelled as one in the report, whose caption
points at the A/A recipe in WORKFLOW.md as the way to measure a pack's floor properly. It is
the largest run-to-run spread seen within any single case's single arm during an A/B iteration
— a max over six numbers at three runs each — and the distinction matters here, because the
whole of the widening from 0.1571 to 0.2357 is one run of one case: `conflict-before-spending`
/ `old_skill` scored 1.0, 0.75, 1.0 under opus and 1.0, 0.5, 1.0 under haiku. `first-pack` /
`old_skill`, which supplies the 0.1571, is 0.1571 under opus and 0.1572 under haiku. So the
honest statement is that a max-of-six statistic moved when a single run's verdict moved, which
is what a max-of-six statistic does; it is not evidence that the smaller judge is the noisier
reader, and it would take an actual A/A pack under each judge to establish that.

Both deltas sit inside the spread observed in their own reading, so neither supports a claim
about the skill from the headline number, which is what iteration 13 already said. The two
judges disagree by 0.0278 on the delta, and the whole of that disagreement is on the baseline
arm — the `with_skill` mean is identical to four places under both judges, out of two case-level
movements in opposite directions cancelling rather than out of the judges agreeing case by case.

Of the 40 per-criterion tallies in the report, 6 are mechanical assertions on
`conflict-before-spending` that no judge ever reads, and they are identical by construction. Of
the 34 the judge actually grades, 25 are identical and 9 moved, spread over 7 distinct
criteria: four on `first-pack`, three on `flat-delta`, two on `conflict-before-spending`. Eight
of the nine moved by one run in three; one moved by two, `flat-delta` / `old_skill` on "reads
the spread in the numbers as variation between cases rather than between runs", from 0/3 under
opus to 2/3 under haiku.

The disagreement is not spread evenly over the arms, and this is the part to be careful about.
Seven of the nine movements land on `old_skill`, and five of those seven are downward: haiku
scores the baseline arm lower than opus does, while it splits one up and one down on
`with_skill`. That asymmetry is the whole of the delta difference, and it is arm-correlated
disagreement — precisely the shape blindness cannot separate from a real effect, arriving here
from the judge rather than from the runs. Nine movements over three cases cannot tell that from
chance, so it supports a caution rather than a finding: a judge can disagree with another judge
in an arm-correlated way, and nothing in the harness would flag it. Measuring it needs more
cases, not more runs.

The criterion iteration 13 rested its reading on is judge-stable. `first-pack`'s coverage
criterion — that between them the cases cover the thing the skill exists to do, the condition
the skill's instructions single out, and the same job by a different route — is 3/3 against 0/3
under both judges. That is the tally the variant-slot prose was written to move, and a second
judge reads it the same way.

One criterion behaves differently in kind rather than in degree, and it is the one that moved
by two runs. `flat-delta`'s "reads the spread as variation between cases" scored 0/3 in both
arms under opus, and 1/3 and 2/3 under haiku. A criterion that nothing satisfies under one
judge and most runs satisfy under another is the one place on this pack where the judge, rather
than the sample, decides what the tally says. `flat-delta`'s ambient-conflict criterion is the
contrasting case: 0/3 in both arms under both judges, which makes it a case-authoring signal —
nothing in either arm does the thing — rather than anything about the judge.

## What the two passes cost

Both readings record `judge_failures: none`, so the two-verdict fencing protocol held on the
smaller judge; it is not a contrast, and the contrast that exists runs the other way. Opus
needed 11 judging calls for 9 pairs, two first attempts on `eval-3` failing with "the judge did
not return a verdict this harness can read" before the retry succeeded. Haiku needed 9 calls
and no retries. That also makes the token comparison uneven: opus's 236,145 judge tokens
include roughly 42,000 spent on calls that produced nothing, against haiku's 400,442 across
nine clean calls.

In money the smaller judge was much cheaper — `$0.5611` against `$1.4222`, summed from
`calls[].cost_usd` — so haiku read the same nine pairs for about 40% of the cost while
spending 70% more tokens.

## What this does and does not settle

The reading of iterations 12 and 13 survives a change of judge. The headline stayed inside the
observed spread under both judges, the load-bearing criterion did not move, and three quarters
of the judge-graded tallies are identical.

What it does not settle is self-preference, which is the specific thing WORKFLOW step 1 warns
about. Neither judge is the runner: both readings had `claude-sonnet-5` graded by something
else, so this bounds within-family judge-size sensitivity and says nothing about a runner
grading its own completions. Judging these same transcripts with `claude-sonnet-5` is the
measurement that would, and it is now the cheap one to make, since the transcripts are on disk
and the mechanism above re-reads them for judge spend alone.

It also does not settle whether the judge choice changes the resolution of the instrument. The
suggestive number — the widening spread — turned out to rest on one run, and answering the
question properly means running an A/A pack under each judge rather than reading a max-of-six
out of an A/B iteration.

Three cases and three runs, one pack, both judges inside the Claude family, and one of the two
passes on a newer runtime. Step 1's requirement to name the judge stands as discipline on that
basis rather than as a defended claim about how much the choice matters.
