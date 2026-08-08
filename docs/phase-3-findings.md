# Phase 3 findings

What running the assembled loop against the real runtime showed, as opposed to what
the fake adapter agreed with. One iteration, two cases, both arms, judged blind:
`sonnet` for the runs and the judge, seed `live-1`.

## 1. A headless transcript is one sentence, so a judge shown only transcripts grades nothing

The plan says the judge is handed both transcripts. Measured, a `claude -p` run that
writes a file reports that it wrote a file and stops:

```
Written to `outputs/note.md`.
```

Both arms of the first case returned that exact sentence. The files they wrote were
completely different — one was in house style and one was not — and a judge given
only the transcripts would have been deciding between two identical strings, which
is a coin toss dressed as a verdict.

The attempt block therefore carries the produced files as well as the answer, and
carries them verbatim: an earlier version stripped whitespace on the way in, which
removed leading indentation from the very files a formatting case is about.

## 2. `--judge-model sonnet` is not the model that judged

Recorded from the flag, the block said `sonnet`. Read back from the verdicts it says
`claude-sonnet-5`. Provenance resolving the runner and not the judge is worse than
resolving neither, because the reader has no way to tell which fields are aliases,
and the same alias resolves to a different model as the runtime moves on.

Both are now recorded: `judge_model` is what judged, `judge_model_requested` is what
was asked for, and the same pair exists for the runner.

## 3. The token delta measures turns, not the skill

| | turns | input tokens |
|---|---|---|
| without_skill | 3 | 107,658 |
| with_skill | 5 | 144,392 |

The skill is 417 bytes — call it a hundred tokens. The measured difference is
thirty-seven thousand, because every turn re-reads the cached prefix and the arm
carrying a skill took two more turns. The tokens column is the cost of the behaviour
the skill produced, not the cost of the skill, and reading it as "this skill costs
37k tokens" is wrong by more than two orders of magnitude.

This is not a defect to fix. It is the number that column has always reported, and
it needs saying beside it, which is why the README's limits section leads with it.

## 4. The loop finds real gaps, including in the skill that passed

The second case's with-skill arm failed a prohibition: it wrote a `## v2.4.1`
heading, and the skill says nothing about headings. That is the eval working —
the assertion was not broken and the run was not degraded, the skill simply does
not cover the case. It is also the shape of finding the four-pattern analysis at
the propose gate exists to sort.

## 5. The arms alternated, which is what the manifests are for

`eval-1` put the skill in `run-2` and `eval-2` put it in `run-1`. Assignment is per
case, not per iteration, so a runtime effect that tracks run order cannot line up
with the treatment across a whole pack.

## 6. A judge asked for its verdict first will vote before it has finished thinking

The reply shape asked for `{"passed": ..., "reasoning": ...}`. A judge grading a
bullet that read `- Crash on an empty search query` returned:

```json
{"passed": true,
 "reasoning": "Single bullet with past-tense verb 'Crash'... wait, checking: bullet reads
  '- Crash on an empty search query' which does not begin with a past-tense verb, so it
  fails the expected outcome."}
```

The verdict and the reasoning in one object contradict each other, and the verdict is
the one that was scored. A model commits to whichever field it emits first, so asking
for the verdict first is asking it to decide before it has read what it is about to
say. The shape now asks for the reasoning first.

Four verdicts before the change included one contradiction; four after it included
none, which is evidence and not proof. What makes it visible at all is that the
reasoning is recorded beside the verdict in `judge_grading.json`, so a reader can
see the two disagree — a judge that returned a bare boolean would have been wrong
silently.

Note which way this one cut: the contradiction handed a pass to the baseline arm, so
it *understated* the delta. A judge failure mode does not have to favour the skill to
be worth fixing.
