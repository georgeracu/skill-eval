# Eval results — iteration-10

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
| with_skill | 0.5556 (±0.4157, n=3) | 48.0876 (±19.7505, n=3) | 240168.2222 (±120918.093, n=3) |
| old_skill | 0.7778 (±0.1571, n=3) | 52.5488 (±12.2064, n=3) | 259860.0 (±33364.2211, n=3) |

**Delta (with_skill − old_skill):** pass_rate -0.2222, time_seconds -4.46, tokens -19,692

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | with_skill | 2 | 1 |
| first-pack | old_skill | 2 | 1 |
| flat-delta | old_skill | 2 | 1 |
| flat-delta | with_skill | 0 | 3 |
| conflict-before-spending | with_skill | 3 | 0 |
| conflict-before-spending | old_skill | 3 | 0 |
