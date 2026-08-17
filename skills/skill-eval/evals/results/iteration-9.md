# Eval results — iteration-9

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
| with_skill | 0.7778 (±0.3143, n=3) | 47.2336 (±16.943, n=3) | 209903.7778 (±68817.9609, n=3) |
| old_skill | 0.3333 (±0.4714, n=3) | 49.5081 (±11.4127, n=3) | 195969.7778 (±47614.0111, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.4445, time_seconds -2.27, tokens +13,934

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | with_skill | 3 | 0 |
| first-pack | old_skill | 0 | 3 |
| flat-delta | old_skill | 0 | 3 |
| flat-delta | with_skill | 1 | 2 |
| conflict-before-spending | with_skill | 3 | 0 |
| conflict-before-spending | old_skill | 3 | 0 |
