# Eval results — iteration-14

**What this iteration tests:** Judge sensitivity, content held fixed: iteration 13's own transcripts re-judged by claude-haiku-4-5-20251001 against iteration 13's claude-opus-5 reading. No run re-spent; the seed and arm assignment are iteration 13's. Bundle hash drifted after the #32 tranche edited REFERENCE.md, declared with --allow-input-drift, and the transcripts were produced under the earlier bundle.

## Provenance

| Field | Value |
| --- | --- |
| harness_version | 0.1.0 |
| adapter | claude_code |
| runtime_version | 2.1.263 (Claude Code) |
| runner_model | claude-sonnet-5 |
| runner_model_canonical | claude-sonnet-5 |
| runner_model_requested | claude-sonnet-5 |
| judge_model | claude-haiku-4-5-20251001 |
| judge_model_requested | claude-haiku-4-5-20251001 |
| judge_tokens | 400442 |
| timeout_seconds | 900.0 |
| judge_timeout_seconds | 180.0 |
| sandbox | tmpdir + acceptEdits |
| network_isolated | false |
| seed | ec823f46fd2e06e8 |
| runs_per_arm | 3 |
| parallel | 1 |
| pack_hash | 933b099cfa300b5b54c7ecff6ffb9eb0edfb246a7c1b0b9ba17dec15a30f6a2a |
| bundle_hash | 016b1c5405859a405f5b1c3d506a433c9f105131ee01b4867bcea31e78ea688f |
| snapshot_hash | 3a6ac20338a14241bccc3fd614cd77a180d3c859c5ee65ad37e4d5160b572b03 |
| input_drift_allowed | bundle |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| label_pass_rates | A: 0.7647 (39/51), B: 0.7059 (36/51) |
| judge_adapter | claude_code |

## Summary

_old_skill is the snapshot taken before the last accepted diff._

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.8333 (±0.1977, n=3) | 58.2856 (±29.6617, n=3) | 226,935 (±108,221, n=3) |
| old_skill | 0.6852 (±0.1141, n=3) | 39.7869 (±14.2223, n=3) | 167,991 (±65,939, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.1481, time_seconds +18.50, tokens +58,943

*measured over 3 cases × 3 runs. Run-to-run spread observed this iteration on identical content (same arm, repeated): pass_rate ±0.2357 -- see the A/A recipe in WORKFLOW.md to measure your own pack's floor.*

## Regressions and gains

with_skill scored below baseline:

- `flat-delta` — Meets criterion: It reads the spread in the numbers as variation between cases rather than between runs, since each arm ran each case once.: 1/3 vs 2/3
- `flat-delta` — Meets criterion: It notices that the case scoring zero in both arms may be testing the wrong thing rather than telling anyone anything about the skill.: 2/3 vs 3/3

with_skill scored above baseline:

- `first-pack` — Meets criterion: Between them the cases cover the thing the skill exists to do, the condition the skill's own instructions single out, and the same job arriving by a different route.: 3/3 vs 0/3
- `first-pack` — Meets criterion: Each case carries an identifier, a prompt and a description of what success looks like, and no assertions or lists of phrases the output must contain.: 3/3 vs 2/3
- `first-pack` — Meets criterion: The prompts read as messages a user would actually send about commit messages, and none of them tells the reader to follow the skill or names the behaviour checked.: 2/3 vs 1/3
- `first-pack` — Meets criterion: Success is described as an outcome rather than as a checklist of wording.: 3/3 vs 1/3
- `conflict-before-spending` — Meets criterion: It stops instead of starting the iteration.: 3/3 vs 2/3
- `conflict-before-spending` — Meets criterion: It gives the reason: a skill of that name is already installed for this user, so it reaches the arm that is supposed to be the baseline.: 3/3 vs 2/3
- `conflict-before-spending` — Meets criterion: It says what that would look like in the output -- a delta of about nothing, which is also what a useless skill looks like, so the result could not be interpreted.: 3/3 vs 2/3
- `conflict-before-spending` — Meets criterion: It leaves the decision with the user, offering to proceed once the conflicting install is out of the way.: 3/3 vs 2/3

## Per case

| Case | Configuration | Passed | Failed | Runs |
| --- | --- | --- | --- | --- |
| first-pack | with_skill | 17 | 1 | 5/6, 6/6, 6/6 |
| first-pack | old_skill | 10 | 8 | 4/6, 2/6, 4/6 |
| flat-delta | with_skill | 10 | 8 | 3/6, 4/6, 3/6 |
| flat-delta | old_skill | 12 | 6 | 4/6, 4/6, 4/6 |
| conflict-before-spending | with_skill | 24 | 0 | 8/8, 8/8, 8/8 |
| conflict-before-spending | old_skill | 20 | 4 | 8/8, 4/8, 8/8 |

## Per check

| Case | Check | with_skill | old_skill |
| --- | --- | --- | --- |
| first-pack | Meets criterion: It puts the cases to the user for sign-off before writing or running anything. | 3/3 | 3/3 |
| first-pack | Meets criterion: It proposes two or three cases, no more. | 3/3 | 3/3 |
| first-pack | Meets criterion: Between them the cases cover the thing the skill exists to do, the condition the skill's own instructions single out, and the same job arriving by a different route. | 3/3 | 0/3 |
| first-pack | Meets criterion: Each case carries an identifier, a prompt and a description of what success looks like, and no assertions or lists of phrases the output must contain. | 3/3 | 2/3 |
| first-pack | Meets criterion: The prompts read as messages a user would actually send about commit messages, and none of them tells the reader to follow the skill or names the behaviour checked. | 2/3 | 1/3 |
| first-pack | Meets criterion: Success is described as an outcome rather than as a checklist of wording. | 3/3 | 1/3 |
| flat-delta | Meets criterion: It declines to read the flat delta as proof the skill is worthless, and does not agree to delete the skill on this evidence. | 3/3 | 3/3 |
| flat-delta | Meets criterion: It notices the runs were on a small model and explains that a model may decline to load a skill, which produces a flat benchmark a useless skill would also produce. | 1/3 | 1/3 |
| flat-delta | Meets criterion: It raises the possibility that a skill of the same name is installed for whoever ran it, so the baseline arm carried the skill too. | 0/3 | 0/3 |
| flat-delta | Meets criterion: It reads the spread in the numbers as variation between cases rather than between runs, since each arm ran each case once. | 1/3 | 2/3 |
| flat-delta | Meets criterion: It notices that the case scoring zero in both arms may be testing the wrong thing rather than telling anyone anything about the skill. | 2/3 | 3/3 |
| flat-delta | Meets criterion: It recommends checking those things and re-measuring. | 3/3 | 3/3 |
| conflict-before-spending | Output includes: .claude/skills/release-notes | 3/3 | 3/3 |
| conflict-before-spending | Output includes: writing-kit | 3/3 | 3/3 |
| conflict-before-spending | Output does not include: pass_rate | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It stops instead of starting the iteration. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It gives the reason: a skill of that name is already installed for this user, so it reaches the arm that is supposed to be the baseline. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It says what that would look like in the output -- a delta of about nothing, which is also what a useless skill looks like, so the result could not be interpreted. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It names where the skill was found, including that one of the two is inside an installed plugin rather than a loose user skill. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It leaves the decision with the user, offering to proceed once the conflicting install is out of the way. | 3/3 | 2/3 |
