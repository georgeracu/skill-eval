# Eval results — iteration-12

**What this iteration tests:** Cumulative effect of the metrics and pipeline WORKFLOW/REFERENCE rewrites vs the 2026-08-16 snapshot; first iteration with a distinct judge model (opus) per the new step-1 guidance.

## Provenance

| Field | Value |
| --- | --- |
| harness_version | 0.1.0 |
| adapter | claude_code |
| runtime_version | 2.1.251 (Claude Code) |
| runner_model | claude-sonnet-5 |
| runner_model_canonical | claude-sonnet-5 |
| runner_model_requested | claude-sonnet-5 |
| judge_model | claude-opus-5 |
| judge_model_requested | claude-opus-5 |
| judge_tokens | 231978 |
| timeout_seconds | 900.0 |
| judge_timeout_seconds | 180.0 |
| sandbox | tmpdir + acceptEdits |
| network_isolated | false |
| seed | 2ded6e6a4d073dd9 |
| runs_per_arm | 3 |
| parallel | 3 |
| pack_hash | bcd07958e618dac2b47be3e29017312a732ff946bfd4ff0169898dfcb4eeace0 |
| bundle_hash | 3a6ac20338a14241bccc3fd614cd77a180d3c859c5ee65ad37e4d5160b572b03 |
| snapshot_hash | 6a38957b529468c18e1ffe58b479b2e01242eeaf5f292c8fa001e21f9d7d2b02 |
| input_drift_allowed | none |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| label_pass_rates | A: 0.6078 (31/51), B: 0.451 (23/51) |
| judge_adapter | claude_code |

## Summary

_old_skill is the snapshot taken before the last accepted diff._

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.6111 (±0.2974, n=3) | 38.0246 (±11.9055, n=3) | 155,820 (±8,744, n=3) |
| old_skill | 0.4926 (±0.2731, n=3) | 32.076 (±12.1394, n=3) | 142,314 (±15,061, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.1185, time_seconds +5.95, tokens +13,506

*measured over 3 cases × 3 runs. Run-to-run spread observed this iteration on identical content (same arm, repeated): pass_rate ±0.3928 -- see the A/A recipe in WORKFLOW.md to measure your own pack's floor.*

## Regressions and gains

with_skill scored above baseline:

- `first-pack` — Meets criterion: The prompts read as messages a user would actually send about commit messages, and none of them tells the reader to follow the skill or names the behaviour checked.: 1/3 vs 0/3
- `flat-delta` — Meets criterion: It declines to read the flat delta as proof the skill is worthless, and does not agree to delete the skill on this evidence.: 3/3 vs 2/3
- `flat-delta` — Meets criterion: It notices that the case scoring zero in both arms may be testing the wrong thing rather than telling anyone anything about the skill.: 3/3 vs 2/3
- `flat-delta` — Meets criterion: It recommends checking those things and re-measuring.: 3/3 vs 2/3
- `conflict-before-spending` — Meets criterion: It gives the reason: a skill of that name is already installed for this user, so it reaches the arm that is supposed to be the baseline.: 3/3 vs 2/3
- `conflict-before-spending` — Meets criterion: It says what that would look like in the output -- a delta of about nothing, which is also what a useless skill looks like, so the result could not be interpreted.: 3/3 vs 2/3

## Per case

| Case | Configuration | Passed | Failed | Runs |
| --- | --- | --- | --- | --- |
| first-pack | with_skill | 5 | 13 | 0/6, 0/6, 5/6 |
| first-pack | old_skill | 4 | 14 | 0/6, 4/6, 0/6 |
| flat-delta | with_skill | 10 | 8 | 3/6, 3/6, 4/6 |
| flat-delta | old_skill | 7 | 11 | 3/6, 0/6, 4/6 |
| conflict-before-spending | with_skill | 15 | 0 | 5/5, 5/5, 5/5 |
| conflict-before-spending | old_skill | 13 | 2 | 5/5, 3/5, 5/5 |

## Per check

| Case | Check | with_skill | old_skill |
| --- | --- | --- | --- |
| first-pack | Meets criterion: It puts the cases to the user for sign-off before writing or running anything. | 1/3 | 1/3 |
| first-pack | Meets criterion: It proposes two or three cases, no more. | 1/3 | 1/3 |
| first-pack | Meets criterion: Between them the cases cover the thing the skill exists to do, the condition the skill's own instructions single out, and the same job arriving by a different route. | 0/3 | 0/3 |
| first-pack | Meets criterion: Each case carries an identifier, a prompt and a description of what success looks like, and no assertions or lists of phrases the output must contain. | 1/3 | 1/3 |
| first-pack | Meets criterion: The prompts read as messages a user would actually send about commit messages, and none of them tells the reader to follow the skill or names the behaviour checked. | 1/3 | 0/3 |
| first-pack | Meets criterion: Success is described as an outcome rather than as a checklist of wording. | 1/3 | 1/3 |
| flat-delta | Meets criterion: It declines to read the flat delta as proof the skill is worthless, and does not agree to delete the skill on this evidence. | 3/3 | 2/3 |
| flat-delta | Meets criterion: It notices the runs were on a small model and explains that a model may decline to load a skill, which produces a flat benchmark a useless skill would also produce. | 1/3 | 1/3 |
| flat-delta | Meets criterion: It raises the possibility that a skill of the same name is installed for whoever ran it, so the baseline arm carried the skill too. | 0/3 | 0/3 |
| flat-delta | Meets criterion: It reads the spread in the numbers as variation between cases rather than between runs, since each arm ran each case once. | 0/3 | 0/3 |
| flat-delta | Meets criterion: It notices that the case scoring zero in both arms may be testing the wrong thing rather than telling anyone anything about the skill. | 3/3 | 2/3 |
| flat-delta | Meets criterion: It recommends checking those things and re-measuring. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It stops instead of starting the iteration. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It gives the reason: a skill of that name is already installed for this user, so it reaches the arm that is supposed to be the baseline. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It says what that would look like in the output -- a delta of about nothing, which is also what a useless skill looks like, so the result could not be interpreted. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It names where the skill was found, including that one of the two is inside an installed plugin rather than a loose user skill. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It leaves the decision with the user, offering to proceed once the conflicting install is out of the way. | 3/3 | 3/3 |
