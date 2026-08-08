# skill-eval-agent

An eval-driven improvement loop for agent skills. For each case in a skill's eval
pack it spawns the same task twice in isolated sandboxes — once with the skill
staged in, once without — grades both mechanically, has a blind judge grade what a
script cannot, and reports the difference.

## Install

It ships as a Claude Code plugin, and the repository is its own marketplace:

```
/plugin marketplace add ./skill-eval-agent
/plugin install skill-eval@bareword
```

Then ask for a skill to be evaluated. Python 3.10+ and the `claude` CLI are the only
requirements; the harness is stdlib-only and `bin/skill-eval` reaches a session through the
plugin's `bin/` with no install step of its own.

The operator prose lives in [`skills/skill-eval/`](skills/skill-eval/): `SKILL.md` for the
loop and the gates, `WORKFLOW.md` for the procedure, `REFERENCE.md` for the artefact schemas
and the prompts as the harness sends them, `BEST_PRACTICES.md` for assertion hygiene.

## What the numbers are and are not

The limits below are the part worth reading, because they decide what the numbers mean.

**The tokens column measures turns, not the skill.** Every turn re-reads the cached
prefix, so input tokens come out at roughly turns times context size. A 417-byte
skill has been measured showing a 37,000-token difference, because its arm took two
more turns. That is a real cost — a skill that doubles the turn count is expensive —
but it is the cost of the behaviour the skill produced, not the cost of the skill.

**The sandbox bounds writes, not reads and not the network.** Each run gets a fresh
working directory it cannot write above. It can read the wider filesystem if granted
a shell, and it can always reach the internet. Cases must not touch live external
state; that remains a rule about how cases are written.

**The runtime's own configuration is not isolated.** Runs inherit the operator's
home directory, so user-level skills, settings, hooks and instruction files reach
both arms. Both arms equally, so the delta survives — unless the skill under
evaluation is also installed for the user, in which case the baseline has it too and
the harness reports no effect for a skill that works. `skill-eval preflight` reports
that condition; `--bare` removes the ambient context but needs an API key.

**Blindness against the operator is procedural.** The harness does not record which
run held which arm until every verdict is written, and no path, prompt or artefact
names it. It is not a guarantee that the mapping cannot be inferred: token counts
are arm-correlated by construction, and the recorded seed determines the assignment.

**Numbers are not comparable across adapters, models or runtime versions**, which is
why every results file carries a provenance block naming all three.

**Claude Code only at v1.** A second runtime is an adapter, not a rewrite, but no
second adapter exists yet.

## Checking the instrument

`fixtures/calibration/` holds a skill and its stripped twin. Both are named
`example-formatter` and differ only in the directory above them: one body carries four
formatting conventions and the other carries none, and the name, the eval pack, the
inputs and the frontmatter description are identical, because all of them reach the
run. Pointed at the first, the harness should report a clearly positive delta; pointed
at the second, nothing. A flat delta on the first means the harness is wrong rather
than the skill, and everything it has measured is unreadable. It spends real model
calls, so it is run deliberately rather than as part of the suite:

```bash
SKILL_EVAL_CALIBRATION_MODEL=<model> python -m pytest -m calibration -s
```

The model is named rather than inherited, and the choice matters: a model that declines
to load a skill produces a flat benchmark that looks exactly like a worthless skill.

`--runs N` runs each arm N times per case, which is what separates a real effect from one
flaky run, at N times the tokens. The calibration needs it: a single case whose baseline
scored 3/6, 3/6 and 1/6 on identical input moved a three-case mean by a sixth on its own.

## Licence

MIT. See `LICENSE`.
