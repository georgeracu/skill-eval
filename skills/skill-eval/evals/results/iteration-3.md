# Eval results — iteration-3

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
| seed | f0501e2248fd5ab7 |
| cases_total | 3 |
| cases_included | 3 |
| cases_degraded | none |
| judge_failures | none |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.5555 (±0.3143, n=3) | 34.4244 (±6.557, n=3) | 191031.5556 (±72991.3231, n=3) |
| without_skill | 0.1111 (±0.1571, n=3) | 81.0471 (±46.4573, n=3) | 269766.8889 (±112771.3601, n=3) |

**Delta (with_skill − without_skill):** pass_rate +0.4444, time_seconds -46.62, tokens -78,735

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | without_skill | 0 | 3 |
| first-pack | with_skill | 1 | 2 |
| flat-delta | with_skill | 1 | 2 |
| flat-delta | without_skill | 1 | 2 |
| conflict-before-spending | without_skill | 0 | 3 |
| conflict-before-spending | with_skill | 3 | 0 |
