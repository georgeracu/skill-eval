# Eval results — iteration-2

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
| seed | 2ce1d03e2ccbd5fb |
| cases_total | 3 |
| cases_included | 1 |
| cases_degraded | none |
| judge_failures | conflict-before-spending: the judge did not return a verdict this harness can read, first-pack: the judge did not return a verdict this harness can read, first-pack: the judge did not return a verdict this harness can read |
| runs_per_arm | 3 |

## Summary

| Configuration | Pass rate | Time (s) | Tokens |
| --- | --- | --- | --- |
| with_skill | 0.3333 (±0.0, n=1) | 55.4347 (±0.0, n=1) | 166746.3333 (±0.0, n=1) |
| without_skill | 0.3333 (±0.0, n=1) | 35.2587 (±0.0, n=1) | 124233.6667 (±0.0, n=1) |

**Delta (with_skill − without_skill):** pass_rate +0.0000, time_seconds +20.18, tokens +42,513

## Per case

| Case | Configuration | Passed | Failed |
| --- | --- | --- | --- |
| flat-delta | with_skill | 1 | 2 |
| flat-delta | without_skill | 1 | 2 |

## Excluded from the aggregate

These cases did not complete and are not counted above:

- `eval-1`
- `eval-3`
