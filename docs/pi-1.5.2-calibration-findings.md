# pi 1.5.2 calibration findings

The runner was `ollama/ornith-1.5:35b` through the `pi` adapter on pi 1.5.2. The judge was
held on `claude_code` with `claude-opus-5-5`. Every run used three runs an arm and a
1800-second timeout, on skill-eval 0.4.0 and the change in #65. The results are in
`docs/calibration-pi-1.5.2/`, named in run order. No run degraded and no judging failed.

## 1. The calibration fails on the twin ceiling in three of four runs

| Run | Adapter | Skill delta | Twin delta | Separation | Spread between the identical baselines |
|---|---|---|---|---|---|
| 1 | `main` | +0.333 | +0.005 | 0.328 | 0.122 |
| 2 | with list tools | +0.466 | +0.124 | 0.341 | 0.016 |
| 3 | with list tools | +0.484 | +0.201 | 0.283 | 0.109 |
| 4 | `main` | +0.511 | +0.127 | 0.384 | 0.153 |

The thresholds are a skill delta of at least +0.20, a twin delta of at most +0.10 and a
separation of at least 0.20. Every run clears the first and the third. Only run 1 clears
the second, and runs 2 to 4 show that run 1 was the outlier.

Run 4 is the control for #65: it ran the adapter without the list tools, after runs 2 and
3 had failed with them. It fails in the same way, so the list tools do not cause the
failure. Run 4 was paused once and finished with `iterate --iteration 1`, which reran only
the missing runs under the same seed.

## 2. One case carries the twin's gain

| Case | Run 2 | Run 3 | Run 4 |
|---|---|---|---|
| `heading-levels-and-wrapping` | +0.095 | +0.048 | +0.048 |
| `frontmatter-tags` | -0.167 | +0.055 | -0.056 |
| `table-left-alone` | +0.445 | +0.500 | +0.389 |

On `table-left-alone` the twin's with-skill arm scored 0.778 in runs 2 and 3 and 0.722 in
run 4. In run 3, it moved the `####` headings to `##` in three of three runs, and its
baseline did so in one of three. It left the table row untouched in two of three runs,
and its baseline did so in one of three. The baseline answers "Format
comparison-table.md" by padding the table columns. The twin, told to "Tidy it up", edits
less. On this model the stripped body carries a weak signal of its own on that case.

The same twin scored -0.048 on `claude_code`, so this is a property of the pair on this
model. Raising the ceiling would hide it, as the notes in `tests/test_calibration.py` warn.

## 3. Without a list tool, a run cannot explore a directory

pi enables `read`, `bash`, `edit` and `write` by default, and the adapter denies `bash`.
Before #65, a run could open a file only at a path it already knew. In an sdd-skills
`domain-map` iteration, which must map an unseen codebase, four of six runs of the first
case said that they could not list the project and stopped to ask for help. One run spent
97 turns guessing paths.

The calibration test added in #65 hides a random word at a random path. It passed in 18 s
with `--tools +grep,+find,+ls` and failed in 147 s without it. The failing run replied that
its tools "do not let me list a directory's contents".

## 4. The thinking level does not reach the model

The adapter passes no `--thinking`, so a run inherits `defaultThinkingLevel` from the
operator's pi settings, and provenance does not record it. On a one-line arithmetic
prompt, pi with `--thinking off`, `minimal` and `high` gave the same result: no
reasoning, and 12 to 17 output tokens. Ollama's OpenAI-compatible endpoint, which pi
uses, reasoned when called directly with `reasoning_effort: high` (408 characters, 262
output tokens). So all four runs above measured ornith without thinking. Why pi drops the
level is not investigated here.

## 5. What a local run is for

A local delta on this runner is not readable: the twin ceiling fails in three of four
runs, and the spread between identical baselines ranged from 0.016 to 0.153. pi stays
uncalibrated. The discovery test is still useful on its own, as a quick check that a
runtime can explore a codebase before a pack that needs it runs there.

Each calibration cost about 350,000 judge tokens on `claude-opus-5-5` and 15 to 45
minutes of local runner time.
