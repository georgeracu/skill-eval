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
| first-pack | with_skill | 13 | 5 | 0.50, 0.83, 0.83 |
| first-pack | old_skill | 8 | 10 | 0.00, 0.50, 0.83 |
| flat-delta | old_skill | 10 | 8 | 0.50, 0.50, 0.67 |
| flat-delta | with_skill | 11 | 7 | 0.50, 0.83, 0.50 |
| conflict-before-spending | with_skill | 15 | 0 | 1.00, 1.00, 1.00 |
| conflict-before-spending | old_skill | 15 | 0 | 1.00, 1.00, 1.00 |
