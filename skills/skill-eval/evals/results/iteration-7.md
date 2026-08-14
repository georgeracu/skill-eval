# Eval results — iteration-7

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
| with_skill | 0.5555 (±0.3143, n=3) | 48.3214 (±17.016, n=3) | 224250.2222 (±81128.5329, n=3) |
| old_skill | 0.7778 (±0.3143, n=3) | 43.7782 (±11.0015, n=3) | 231160.5556 (±82397.9088, n=3) |

**Delta (with_skill − old_skill):** pass_rate -0.2223, time_seconds +4.54, tokens -6,910

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | old_skill | 3 | 0 |
| first-pack | with_skill | 1 | 2 |
| flat-delta | with_skill | 1 | 2 |
| flat-delta | old_skill | 1 | 2 |
| conflict-before-spending | with_skill | 3 | 0 |
| conflict-before-spending | old_skill | 3 | 0 |
