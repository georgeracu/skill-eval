# Judge sensitivity: iterations 14 and 15 against iteration 13

WORKFLOW step 1 requires the judge model to be agreed separately, on the grounds that an
unnamed judge is the runner grading itself and that self-preference is arm-correlated noise
blindness cannot separate from a real effect. Iterations 12 and 13 honoured the requirement —
`claude-sonnet-5` runner, `claude-opus-5` judge — but nothing had ever tested the premise, and
iteration 13's whole reading rested on per-criterion tallies that one judge produced and nobody
had checked against a second reader.

Iteration 14 re-reads iteration 13's transcripts with a smaller judge. Iteration 15 re-reads
the same transcripts with `claude-sonnet-5` — the model that produced them — which is the
self-preference test iteration 14 could not make.

## Method

Iteration 13's workspace was copied to `iteration-14/` and again to `iteration-15/`, every
`judge_grading.json` and `judge-N.json` removed, and each iteration resumed with its own
`--judge-model`. `iteration.json` was copied wholesale, so the seed
(`ec823f46fd2e06e8`), the run count and the arm assignment are iteration 13's — a fresh seed
would have made the two readings incomparable and the exercise pointless. All 18 runs took the
reuse branch at `iterate.py:489`, which is taken when `is_graded(run_dir) and not
benchmark.failed(run_dir)`; `pending` is that condition's negation and was empty, so no run was
re-spawned and the transcripts are byte-identical between the two workspaces.

The runner side genuinely did not move, but "only the judge changed" would overstate it. Three
things in the published provenance differ between iteration 13 and the two re-readings besides
the judge: `runtime_version` 2.1.251 to 2.1.263, because the judging passes ran months later on
an upgraded Claude Code; `parallel` 3 to 1, which bears on `time_seconds` and on nothing else
here, since judge calls never parallelise; and `input_drift_allowed` none to `bundle`, because
the #32 tranche edited `REFERENCE.md` after these runs were spawned. The pack and snapshot
hashes are unchanged, and the transcripts were produced under the earlier bundle rather than
re-produced under the current one. Iterations 14 and 15 match each other on all three, so they
are the cleaner pair to compare and iteration 13 is the one carrying a runtime difference.

Blindness was already discharged for this transcript set before iteration 14 was judged —
iteration 13 is published, so arm identity for these runs was public in `iteration-13.md` —
while the judge itself sees only fenced transcripts either way, as it does in any iteration.

## What moved

| judge | with_skill | old_skill | delta | largest within-arm spread |
| --- | --- | --- | --- | --- |
| `claude-opus-5` (iteration 13) | 0.8333 | 0.7130 | +0.1203 | ±0.1571 |
| `claude-haiku-4-5-20251001` (iteration 14) | 0.8333 | 0.6852 | +0.1481 | ±0.2357 |
| `claude-sonnet-5` = the runner (iteration 15) | 0.7778 | 0.6806 | +0.0972 | ±0.2079 |

All three deltas sit inside the spread observed in their own reading, so no judge turns this
pack's headline into a callable result. They span 0.0509 between them, about a third of the
narrowest spread.

The last column is not an A/A floor and is not labelled as one in the report, whose caption
points at the A/A recipe in WORKFLOW.md as the way to measure a pack's floor properly. It is
the largest run-to-run spread seen within any single case's single arm during an A/B iteration
— a max over six numbers at three runs each — and the distinction matters here, because the
whole of the widening from 0.1571 to 0.2357 is one run of one case: `conflict-before-spending`
/ `old_skill` scored 1.0, 0.75, 1.0 under opus and 1.0, 0.5, 1.0 under haiku. `first-pack` /
`old_skill`, which supplies the 0.1571, is 0.1571 under opus and 0.1572 under haiku. So the
honest statement is that a max-of-six statistic moved when a single run's verdict moved, which
is what a max-of-six statistic does; it is not evidence that the smaller judge is the noisier
reader, and it would take an actual A/A pack under each judge to establish that. The third
reading confirms the caution rather than resolving it: sonnet sits at ±0.2079, between the two,
so the column does not order by model size either.

The rest of this section compares opus with haiku, which is the pair iteration 14 was run to
examine; `claude-sonnet-5` has its own section below, because the question it answers is
different. Those two disagree by 0.0278 on the delta, and the whole of that disagreement is on
the baseline arm — the `with_skill` mean is identical to four places under both, out of two
case-level movements in opposite directions cancelling rather than out of the judges agreeing
case by case.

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

## Self-preference

The runner judging its own output is the strictest of the three readers, not the most
flattering. Across the 34 judge-graded tallies it passes 72 against opus's 77 and haiku's 75,
and it produces the smallest delta of the three at +0.0972. Five tallies moved against opus and
every one moved downward: three on `with_skill` and two on `old_skill`, so it is marginally
harsher on the treated arm, which shrinks the delta rather than inflating it.

That is worth separating from what the harness could even show. Both arms are the same runner's
completions — the arms differ by whether the skill bundle was staged, not by who wrote the
answer — so a judge that flatters its own prose lifts both arms together and leaves the delta
alone. Self-preference can only tilt a delta here if it is arm-correlated, which would mean the
skill shaped the treated arm into something the judge recognises as more its own. Nothing like
that shows up: the movement is a level shift, in the strict direction, spread across both arms.

Agreement between judges is not ordered by model size, and haiku rather than the self-judge is
the outlier:

| pair | identical tallies |
| --- | --- |
| opus ↔ sonnet | 29/34 (85%) |
| opus ↔ haiku | 25/34 (74%) |
| haiku ↔ sonnet | 22/34 (65%) |
| all three | 21/34 (62%) |

And the criterion iteration 13 rested its reading on holds under every judge: `first-pack`'s
coverage criterion is 3/3 against 0/3 under opus, haiku and sonnet alike.

## What the three passes cost

All three readings record `judge_failures: none`, so the two-verdict fencing protocol held on
every judge — but only one of them managed it first time on every pair.

| judge | calls for 9 pairs | unreadable first attempts | judge tokens | cost |
| --- | --- | --- | --- | --- |
| opus | 11 | 2 (42,102 tokens) | 236,145 | $1.4222 |
| haiku | 9 | 0 | 400,442 | $0.5611 |
| sonnet | 9 | 0 | 433,150 | $1.0575 |

The largest judge is the one that needed retries: two first attempts on `eval-3` failed with
"the judge did not return a verdict this harness can read", so opus's 236,145 tokens include
42,102 that bought nothing, and its apparent token frugality against the other two is partly an
artefact of how it spends — fewer, denser calls, two of which had to be redone. In money the
ordering is haiku, sonnet, opus, and haiku read the same nine pairs for about 40% of opus's
cost while spending 70% more tokens.

## What this does and does not settle

The reading of iterations 12 and 13 survives a change of judge, twice. The headline stayed
inside the observed spread under all three judges, the load-bearing criterion is 3/3 against
0/3 under all three, and 21 of the 34 judge-graded tallies are identical across every reading.

WORKFLOW step 1's stated reason for naming the judge is not what the measurement supports. The
warning is about self-preference, and the runner grading its own completions turned out to be
the strictest reader of the three and to produce the smallest delta. On this harness that is
close to structural rather than lucky: both arms are the same runner's output, so a judge's
preference for its own prose lifts both arms and cancels in the delta unless the preference is
arm-correlated, and nothing here is. The requirement to name the judge should be re-grounded on
comparability — three judges produced three deltas spanning 0.0509 on identical transcripts, so
two iterations judged by different models are not comparable however honest each judge is —
rather than on self-flattery. That is a change to the skill's own prose and therefore arm
content, so it is filed rather than made here.

What none of this settles is whether the judge choice changes the resolution of the instrument.
The suggestive number — the spread — turned out to rest on one run, and it does not order by
model size in the third reading either. Answering that properly means running an A/A pack under
each judge rather than reading a max-of-six out of an A/B iteration.

Three cases and three runs, one pack, all three judges inside the Claude family, and iteration
13 on an older runtime than the two re-readings. Naming the judge stands as discipline on that
basis; the specific claim about self-preference does not.
