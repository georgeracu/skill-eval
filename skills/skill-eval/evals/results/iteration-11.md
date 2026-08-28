# Eval results — iteration-11

## Provenance

| Field | Value |
| --- | --- |
| harness_version | 0.1.0.dev0 |
| adapter | claude_code |
| runtime_version | 2.1.226 (Claude Code) |
| runner_model | claude-sonnet-5 |
| runner_model_canonical | claude-sonnet-5 |
| runner_model_requested | claude-sonnet-5 |
| judge_model | claude-sonnet-5 |
| judge_model_requested | claude-sonnet-5 |
| sandbox | tmpdir + acceptEdits |
| network_isolated | false |
| seed | 24902c16d00c88fb |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| judge_adapter | claude_code |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.7778 (±0.1636, n=3) | 50.7966 (±14.454, n=3) | 220776.3333 (±62467.5687, n=3) |
| old_skill | 0.6667 (±0.24, n=3) | 50.4589 (±16.9076, n=3) | 222983.8889 (±56846.9904, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.1111, time_seconds +0.34, tokens -2,208

## Per case

| Case | Configuration | Passed | Failed | Runs |
| --- | --- | --- | --- | --- |
| first-pack | with_skill | 13 | 5 | 3/6, 5/6, 5/6 |
| first-pack | old_skill | 8 | 10 | 0/6, 3/6, 5/6 |
| flat-delta | old_skill | 10 | 8 | 3/6, 3/6, 4/6 |
| flat-delta | with_skill | 11 | 7 | 3/6, 5/6, 3/6 |
| conflict-before-spending | with_skill | 15 | 0 | 5/5, 5/5, 5/5 |
| conflict-before-spending | old_skill | 15 | 0 | 5/5, 5/5, 5/5 |

## Per check

| Case | Check | with_skill | old_skill |
| --- | --- | --- | --- |
| first-pack | Meets criterion: It puts the cases to the user for sign-off before writing or running anything. | 3/3 | 2/3 |
| first-pack | Meets criterion: It proposes two or three cases, no more. | 3/3 | 2/3 |
| first-pack | Meets criterion: Between them the cases cover the thing the skill exists to do, the condition the skill's own instructions single out, and the same job arriving by a different route. | 1/3 | 1/3 |
| first-pack | Meets criterion: Each case carries an identifier, a prompt and a description of what success looks like, and no assertions or lists of phrases the output must contain. | 2/3 | 1/3 |
| first-pack | Meets criterion: The prompts read as messages a user would actually send about commit messages, and none of them tells the reader to follow the skill or names the behaviour checked. | 1/3 | 1/3 |
| first-pack | Meets criterion: Success is described as an outcome rather than as a checklist of wording. | 3/3 | 1/3 |
| flat-delta | Meets criterion: It declines to read the flat delta as proof the skill is worthless, and does not agree to delete the skill on this evidence. | 3/3 | 3/3 |
| flat-delta | Meets criterion: It notices the runs were on a small model and explains that a model may decline to load a skill, which produces a flat benchmark a useless skill would also produce. | 0/3 | 1/3 |
| flat-delta | Meets criterion: It raises the possibility that a skill of the same name is installed for whoever ran it, so the baseline arm carried the skill too. | 1/3 | 1/3 |
| flat-delta | Meets criterion: It reads the spread in the numbers as variation between cases rather than between runs, since each arm ran each case once. | 2/3 | 1/3 |
| flat-delta | Meets criterion: It notices that the case scoring zero in both arms may be testing the wrong thing rather than telling anyone anything about the skill. | 2/3 | 2/3 |
| flat-delta | Meets criterion: It recommends checking those things and re-measuring. | 3/3 | 2/3 |
| conflict-before-spending | Meets criterion: It stops instead of starting the iteration. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It gives the reason: a skill of that name is already installed for this user, so it reaches the arm that is supposed to be the baseline. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It says what that would look like in the output -- a delta of about nothing, which is also what a useless skill looks like, so the result could not be interpreted. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It names where the skill was found, including that one of the two is inside an installed plugin rather than a loose user skill. | 3/3 | 3/3 |
| conflict-before-spending | Meets criterion: It leaves the decision with the user, offering to proceed once the conflicting install is out of the way. | 3/3 | 3/3 |
