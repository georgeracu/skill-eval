# Eval results — iteration-6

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
| seed | 4b38dcab8f315990 |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.4444 (±0.4157, n=3) | 52.6464 (±19.9834, n=3) | 221484.4444 (±69442.5263, n=3) |
| old_skill | 0.3333 (±0.2722, n=3) | 45.9231 (±13.1407, n=3) | 214337.6667 (±49678.9977, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.1111, time_seconds +6.72, tokens +7,147

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | with_skill | 1 | 2 |
| first-pack | old_skill | 2 | 1 |
| flat-delta | old_skill | 0 | 3 |
| flat-delta | with_skill | 0 | 3 |
| conflict-before-spending | with_skill | 3 | 0 |
| conflict-before-spending | old_skill | 1 | 2 |
