# Eval results — iteration-8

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
| seed | 925091866c3bab77 |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| judge_adapter | claude_code |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.5555 (±0.3143, n=3) | 38.6406 (±10.7062, n=3) | 201643.2222 (±63931.0215, n=3) |
| old_skill | 0.5555 (±0.3143, n=3) | 38.4243 (±12.174, n=3) | 233945.5556 (±113669.4721, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.0000, time_seconds +0.22, tokens -32,302

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | old_skill | 1 | 2 |
| first-pack | with_skill | 1 | 2 |
| flat-delta | with_skill | 1 | 2 |
| flat-delta | old_skill | 1 | 2 |
| conflict-before-spending | with_skill | 3 | 0 |
| conflict-before-spending | old_skill | 3 | 0 |
