# Calibration fixtures

`example-formatter` and `example-formatter-bare` are a skill and its stripped twin.
They carry the same eval pack, the same input files and the same description; one
carries four formatting conventions in its body and the other carries none.

They are not examples of skills worth writing. They exist to answer one question
about the harness: pointed at a skill whose effect is known in advance, does it
report that effect? A clearly positive delta on the first and a flat one on the
second is the instrument reading true. A flat delta on the first means the harness
is wrong, and everything it has measured so far is unreadable.

The run costs real model calls, so it is a command run deliberately rather than part
of the suite:

```bash
SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s
```

The model matters. A model that declines to load a skill produces a flat benchmark
that looks exactly like a worthless skill, which was measured in phase 2 and is why
`provenance.runner_model` records what actually ran. Calibrate on a model that
invokes skills reliably.
