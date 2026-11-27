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

## 4. The thinking level reaches the model, which treats it as a switch

The adapter passed no `--thinking`, so a run inherited `defaultThinkingLevel` from the
operator's pi settings, `minimal` here, and provenance did not record it. A first probe
read this as pi dropping the level: on a one-line arithmetic prompt, `--thinking off`,
`minimal` and `high` gave the same result. That prompt needed almost no reasoning, and
the reading was wrong (#67).

A logging proxy between pi and Ollama 0.40.16 shows that pi sends the level as
`reasoning_effort` (`minimal`, `high`) and sends no field for `off`. Called directly with
a multi-step arithmetic prompt, three samples a condition, ornith reasoned with no field
(1,262 to 3,397 characters), with `minimal`, `low` and `high` (1,722 to 5,543), and not
at all with `none` (0, 0, 0). Through pi, `off` and `high` both reasoned (302 to 682
characters). So Ollama treats the field as on or off, an absent field is on, and every
run above measured ornith with thinking on. A model entry in pi's `models.json` with
`"thinkingLevelMap": {"off": "none"}` makes pi send `none` for `off`, and ornith then did
not reason.

Since #67 the adapter passes `--thinking minimal` on every run and the sandbox string
names it, so later runs compare with the four above.

## 5. What a local run is for

A local delta on this runner is not readable: the twin ceiling fails in three of four
runs, and the spread between identical baselines ranged from 0.016 to 0.153. pi stays
uncalibrated. The discovery test is still useful on its own, as a quick check that a
runtime can explore a codebase before a pack that needs it runs there.

Each calibration cost about 620,000 to 840,000 judge tokens on `claude-opus-5-5`, across
both halves, and 15 to 45 minutes of local runner time.

## 6. The twin after the table case names the procedure (#68)

The run-4 transcripts of `table-left-alone` showed the baselines failing on procedure
rather than formatting. One invented a different table without reading the file, and one
saved nothing. The twin's workflow told its with-skill arm to read the named file and
keep its name, and its baseline was not told that. The case prompt now names those steps
and asks for a report of the changes, so every arm gets the twin's whole workflow.

Three more runs on the same runner and judge, with #67 and #69 applied, are in
`docs/calibration-pi-1.5.2/run-5-table-case-prompt.json` to `run-7-...`:

| Run | Skill delta | Twin delta | Separation | Twin on `table-left-alone` |
|---|---|---|---|---|
| 5 | +0.534 | +0.016 | 0.519 | +0.222 |
| 6 | +0.479 | +0.122 | 0.357 | +0.167 |
| 7 | +0.445 | +0.238 | 0.206 | +0.445 |

The twin cleared its ceiling in one run of three. Its gain on `table-left-alone` fell from
a mean of +0.44 over runs 2 to 4 to +0.28, but it did not go away, and in run 7 it also
appeared on `frontmatter-tags`. Every arm now gets the same procedure, so what remains is
the twin's "Tidy it up" and the act of reading a skill file at all. On this model that
alone changes the result, which is the effect the ceiling exists to catch. Emptying the
twin further would stop it testing that, so pi stays uncalibrated on this model.

Every run recorded its tool calls (#69). No run read another run's files, a
`manifest.json` or a workspace. Three calls in runs 6 and 7 named a path outside the run's
temporary directory: one truncated path, one write that failed and one write that landed
in the system temporary directory.

On `claude_code` with `claude-sonnet-5-5`, in
`docs/calibration-claude-code/sonnet-5-5-table-case-prompt.json`, the changed case left
the twin at 0.000 on `table-left-alone`: both arms scored 0.6 in all six runs. The two
scored cases cleared all three gates, with a skill delta of +0.393, a twin delta of 0.000
and a separation of 0.393. The test still failed, because `frontmatter-tags` was left out
as inconclusive: no with-skill run loaded the skill in either half, and the transcripts
show the conversion done without it. On that machine the case could not measure the
skill.
