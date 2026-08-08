# Eval results — iteration-4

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
| seed | a7968768fb6de271 |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.3333 (±0.0, n=3) | 51.4337 (±10.551, n=3) | 225973.7778 (±81607.9058, n=3) |
| old_skill | 0.3333 (±0.2722, n=3) | 55.8631 (±23.9239, n=3) | 258257.0 (±128430.6115, n=3) |

**Delta (with_skill − old_skill):** pass_rate +0.0000, time_seconds -4.43, tokens -32,283

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | old_skill | 0 | 3 |
| first-pack | with_skill | 1 | 2 |
| flat-delta | with_skill | 1 | 2 |
| flat-delta | old_skill | 1 | 2 |
| conflict-before-spending | with_skill | 1 | 2 |
| conflict-before-spending | old_skill | 2 | 1 |
