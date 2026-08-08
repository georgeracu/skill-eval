# Eval results — iteration-1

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
| seed | b9ff11641d088fd8 |
| cases_total | 3 |
| cases_included | 2 |
| cases_degraded | none |
| judge_failures | flat-delta: the judge did not return a verdict this harness can read |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.5 (±0.5, n=2) | 57.478 (±6.438, n=2) | 408057.5 (±177880.5, n=2) |
| without_skill | 0.0 (±0.0, n=2) | 148.7885 (±96.0655, n=2) | 705048.5 (±514616.5, n=2) |

**Delta (with_skill − without_skill):** pass_rate +0.5000, time_seconds -91.31, tokens -296,991

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| first-pack | with_skill | 0 | 1 |
| first-pack | without_skill | 0 | 1 |
| conflict-before-spending | without_skill | 0 | 1 |
| conflict-before-spending | with_skill | 1 | 0 |

## Excluded from the aggregate

These cases did not complete and are not counted above:

- `eval-2`
