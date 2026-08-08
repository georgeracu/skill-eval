# Eval results — iteration-5

## Provenance

| Field | Value |
| --- | --- |
| harness_version | 0.1.0.dev0 |
| adapter | claude_code |
| runtime_version | 2.1.223 (Claude Code) |
| runner_model | claude-sonnet-5 |
| runner_model_canonical | claude-sonnet-5 |
| runner_model_requested | claude-sonnet-5 |
| judge_model | claude-sonnet-5 |
| judge_model_requested | claude-sonnet-5 |
| sandbox | tmpdir + acceptEdits |
| network_isolated | false |
| seed | bcd537c00a23d516 |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.2222 (±0.1571, n=3) | 51.8916 (±8.2031, n=3) | 253997.1111 (±72141.6625, n=3) |
| old_skill | 0.7778 (±0.1571, n=3) | 49.7581 (±9.0064, n=3) | 227269.1111 (±52456.5506, n=3) |

**Delta (with_skill − old_skill):** pass_rate -0.5556, time_seconds +2.13, tokens +26,728

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | old_skill | 3 | 0 |
| first-pack | with_skill | 1 | 2 |
| flat-delta | with_skill | 0 | 3 |
| flat-delta | old_skill | 2 | 1 |
| conflict-before-spending | with_skill | 1 | 2 |
| conflict-before-spending | old_skill | 2 | 1 |
