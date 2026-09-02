# skill-eval best practices

## Iteration principles

Apply these when proposing a skill diff.

- **Generalise from the feedback.** The skill serves many prompts, not the eval cases. Fix
  the underlying ambiguity; never patch in a phrase that games one assertion.
- **Keep the skill lean.** Fewer, better instructions outperform exhaustive rules. If the
  transcripts show wasted work, propose removals. If pass rates plateau while rules
  accumulate, the skill is probably over-constrained — try removing before adding.
- **Explain the why.** Instructions that carry their reason ("do X, because Y causes Z") are
  followed more reliably than bare directives.
- **Bundle repeated work.** If every run hand-writes the same helper, propose moving it into
  the target skill's `scripts/`.
- **One iteration per invocation.** No auto-iterating to a plateau. The human gate is the
  point, not an obstacle in front of it.

## Assertion hygiene

- An assertion that passes in **both** arms measures the model, not the skill. Flag it as
  inflationary and propose removal or a harder replacement.
- An assertion that fails in **both** is broken, too hard, or checking the wrong thing. Read
  the transcripts before concluding the skill has a gap.
- Prefer a mechanical assertion wherever the check can be phrased as a string or a file
  condition. Scripts are reproducible; judges drift.
- Never assert on harness-controlled path fragments — run directory names, workspace paths,
  the sandbox root. They appear in transcripts by construction, so the assertion measures the
  harness rather than the behaviour.
- Scope a `must_not_include` to `outputs` when a transcript would naturally quote the
  forbidden "before" state while describing the fix.
- Write `expected_output` as one paragraph describing the outcome, in the words the user who
  sent the prompt would use — the worked contrast is in [SKILL.md](SKILL.md#the-loop). It is
  the whole of what the blind judge grades.
- Never let a proposed skill change and the assertion that motivated it be reviewed
  separately. Presented together, overfitting is visible; presented apart, an assertion
  narrowed to what the skill happens to do reads as a tightened check.

## Guardrails

- **Never edit the target skill.** Improvements are diffs presented at the propose gate.
- **Never regenerate an existing pack.** Extend it. Comparability with earlier iterations is
  the reason the numbers mean anything.
- **Fabricated context only.** Cases for workflow skills use invented ticket keys, issue
  numbers, repositories and accounts. A run must never touch live external state: the sandbox
  bounds writes to the working directory, and it bounds nothing about the network.
- **Both gates are mandatory.** There is no flag that skips the case sign-off or the
  proposal. An evaluator that proposes and applies its own edits is grading its own homework.
- **State the coverage with the result.** A pass rate without its model, its `n`, and its
  degraded cases is unreadable in six months and uncomparable between two people. That is
  what the provenance block is for; quote it when you report.

## Common pitfalls

- **Reading the token delta as the cost of the skill.** It is not. Every turn re-reads the
  cached prefix, so input tokens are roughly turns times context: a 417-byte skill produced a
  37,000-token difference because its arm took two more turns. The column is the cost of the
  behaviour the skill produced, which is a real and useful number, and it is wrong as a
  measure of the skill's size by more than two orders of magnitude.
- **Reading a null delta as a worthless skill.** Skills load on the model's judgement, so a
  model that declines to invoke one produces a flat benchmark that looks exactly like a skill
  with no effect. The same case scored 0.33 against 0.33 on a small model and 1.00 against
  0.33 on a larger one. Check `provenance.runner_model` before concluding anything from a
  flat result, and check `preflight`'s `ambient_skill_conflict` — a skill installed for the
  user, plugins included, reaches the baseline arm too, and the harness is then comparing the
  skill with itself.
  Reading identical per-arm pass/fail counts as "the skill wasn't invoked" is the same
  mistake read only one way. A flat delta is consistent with either cause — non-invocation or
  an ambient install of the same name reaching both arms — and they need different checks
  rather than the same one asked twice: a transcript spot-check for the former, since a run
  that never loaded the skill says so if you read it; `preflight`'s `ambient_skill_conflict`
  for the latter, since the transcript of a run carrying the ambient copy reads exactly like
  one that loaded the skill on purpose. Six flat-delta runs measured on this pack converged on
  the first explanation and not one raised the second, which is the failure mode this
  paragraph exists to close.
- **Reading the `stddev` as run-to-run variance.** There is none to read at `--runs 1`: each
  arm runs each case once, so `n` counts cases and the spread is between cases — which the case
  mix is deliberately built to make large. One flaky run moves a whole case's contribution,
  and nothing in the numbers distinguishes that from a real effect. `--runs N` is what buys
  the distinction: each arm runs each case N times and the case's score is pooled over them,
  at N times the tokens. Calibration measured a case whose baseline scored 3/6, 3/6 and 1/6
  on identical input, which moved a three-case mean by a sixth on its own.
- **Trusting the judge with mechanical checks.** `must_include` is grep's job.
- **Believing a passing case you have not read.** A pass rate says a case passed; the
  transcript says whether it passed for the reason you think.
- **Proposing a diff because a diff is expected.** "No change needed; the failing assertion
  is broken" is a valid and common outcome.
- **Running against a symlink.** `preflight` resolves to the physical directory precisely so
  that a snapshot copies the content rather than the link.
- **Expecting an in-repo baseline to work.** It does not, which is why the harness spawns
  every run in a sandbox that cannot see the repository the skill came from. A baseline run
  with access to the tree discovers by reading it the conventions the skill encodes, which
  compresses the delta and leaves the reader weighing token cost as a proxy. Numbers produced
  by a harness without that boundary are not comparable with these.
