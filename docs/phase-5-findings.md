# Phase 5 findings: the calibration gate

The pair is `fixtures/example-formatter` and its stripped twin. Both were measured
against `claude-sonnet-5` on Claude Code 2.1.223, three cases, one run per arm per
case, judged by the same model. Everything below was observed rather than reasoned
about; where a number decided a change to the harness, the run that produced it is
named.

## 1. A tool denial is not proof that a run was stopped

The first measurement never produced a delta. It failed closed on the with-skill run
of `heading-levels-and-wrapping`, which the runner had written down as failed:

```
"failure": "permission denied: Bash", "exit_code": 0, "num_turns": 10,
"duration_ms": 46854, "total_tokens": 338283
```

The transcript shows that run doing the work correctly — all three version headings
promoted from `###` to `##`, three paragraphs rewrapped, the fenced block reported as
copied through untouched — and `outputs/release-notes.md` was there beside it. Ten
turns in, it had also reached for the shell once and been refused.

That refusal is by design and stays. Runs are spawned under `--permission-mode
acceptEdits` with nothing named in `--allowedTools`, because naming a tool there
removes its path check and a run was observed escaping its working directory in phase
0. So `Bash` is denied to every run of every arm, and any file-shaped case will
provoke it sooner or later.

The rule that discarded the run was the problem. A case is dropped whole when either
arm fails, so one denial cost a third of the sample, and the cost fell on the
measurement rather than on the arm that reached for the shell. The adapter now records
the denial and the runner decides, because the runner is the only place that knows
what the case asked for: no answer, or none of the files the case named, and the run
degrades exactly as before. That is the shape the phase 0 capture has — a denied
`Write`, `subtype: success`, and prose asking for permission where the file should be.

## 2. The instrument reads true

The second measurement, after the fix. Pass rates are per run, mechanical assertions
and the judge's verdict together:

| case | with_skill | without_skill |
|---|---|---|
| `heading-levels-and-wrapping` | 7/7 | 5/7 |
| `frontmatter-tags` | 6/6 | 6/6 |
| `table-left-alone` | 6/6 | 1/6 |
| **mean pass rate** | **1.0000** | **0.6270** |

`delta.pass_rate` **+0.373**, `delta.time_seconds` +10.9, `delta.tokens` +79,934.
Three cases in, none degraded, no judge failures.

The skill arm scored every assertion in the pack. The baseline lost the report format
on two cases and, on `table-left-alone`, rewrote the table it was meant to leave alone
and promoted neither malformed heading — 1/6, which is close to the floor a run that
copies its input through unchanged would score.

So the harness reports an effect it was built to measure, on a skill whose effect was
known in advance. That is what phase 5 step 2 exists to establish.

## 3. The twin was not a control, because the description was carrying the conventions

The same measurement put the stripped twin at **+0.111**, over the ceiling the test
held it to. All of it came from one case:

| case | with_skill | without_skill |
|---|---|---|
| `heading-levels-and-wrapping` | 5/7 | 5/7 |
| `frontmatter-tags` | 6/6 | 6/6 |
| `table-left-alone` | 5/6 | 3/6 |

Two cases dead level, and on the third the baseline mangled the table while the twin's
arm did not. Read as one case going differently, which at three cases and one run per
arm is worth about a ninth of the mean, so the ceiling was replaced by a separation
from the skill and the pair was measured again with nothing else changed.

The second measurement refuted that reading:

| | with_skill | without_skill | delta |
|---|---|---|---|
| `example-formatter` | 1.0000 | 0.7381 | **+0.262** |
| `example-formatter-bare` | 0.8413 | 0.7381 | **+0.103** |

The twin at 0.111 and then 0.103 is not one case changing its mind; noise does not
reproduce to a hundredth. And this time the mechanical assertions were level on every
case — the twin's entire margin was two judge verdicts, on cases 1 and 3, where its
arm met the expected outcome and the baseline did not.

The cause was the description, which both halves carried identically:

> Formats and tidies a Markdown document: heading levels, frontmatter, and prose
> wrapping, with a report of each change made.

against the expected outcome the judge grades case 1 on:

> The answer should normalise the heading hierarchy so nothing skips a level, wrap the
> prose without touching the code fence, and report each change against a filename and
> a line number.

The description is a summary of the judging criterion, and it reaches the with-skill
arm of **both** halves. The twin therefore had guidance where it was supposed to have
none, which is precisely the thing the twin exists to be missing.

It arrived as a fix. The step 1 review found the two descriptions differing, which
made a flat result on the twin explainable by a weaker trigger, so they were made
identical — and identical to a description that named the conventions in summary form.
The guard that was supposed to keep conventions out of the twin checked their wording
(`80 characters`, `block list`) and passed a paraphrase of their subject.

The description is now `Formats and tidies a Markdown document.` in both halves, and
the guard checks subject rather than phrasing: neither description may name a heading,
frontmatter, tags, wrapping, 80, a table, code, a report, or a change.

## 4. What the pair can resolve

The skill's own delta moved from **+0.373** to **+0.262** across two runs of an
unchanged fixture. That is the run-to-run spread at one run per arm per case, and it
sets what any threshold here can mean.

A single case going two assertions differently moves the mean by about a ninth, so the
gate asks for an effect of 0.20 and a separation of 0.20 — two of those steps, and
therefore not producible by one case. Both were set from the resolution of the design
rather than from the numbers, but they were set after seeing a sample, which is why
section 5 records a run under them rather than only the runs that motivated them.

The harness has no repetition: each arm runs each case exactly once, and `stddev` in a
results file is spread across cases, not across runs of a case. Everything in sections
3 and 4 is an argument for the `--runs` flag that `claude plugin eval` carries and this
one does not.

## 5. Confirmation

Same model, same cases, same thresholds; the only change since section 3 is the
description. Seeds `df31774567268e6b` and `e43e627c2c15b043`, both drawn fresh.

| | case | with_skill | without_skill |
|---|---|---|---|
| `example-formatter` | `heading-levels-and-wrapping` | 7/7 | 5/7 |
| | `frontmatter-tags` | 6/6 | 6/6 |
| | `table-left-alone` | 6/6 | 3/6 |
| | **mean** | **1.0000** | **0.7381** |
| `example-formatter-bare` | `heading-levels-and-wrapping` | 5/7 | 5/7 |
| | `frontmatter-tags` | 6/6 | 6/6 |
| | `table-left-alone` | 3/6 | 3/6 |
| | **mean** | **0.7381** | **0.7381** |

Skill **+0.262**, twin **0.000**, separation **0.262** against a required 0.20. Three
cases in on both halves, none degraded, no judge failures.

The twin is now a control rather than a second reading: its two arms scored identically
on every case, arm for arm, which is what a bundle carrying no conventions should be
worth. That the whole of the earlier +0.11 disappeared when the description lost its
topic list also settles what it was — the description, not the staging.

So the instrument reads true on a skill whose effect was known in advance, and reads
nothing on the same skill with its conventions removed. Phase 5 step 2 is met.

Two numbers are worth carrying forward. The skill's delta was +0.373, +0.262 and +0.262
across three runs of an unchanged fixture, so the spread at one run per case is roughly
a tenth. And both baselines landed on 0.7381 in the last two measurements, which is the
without-skill arm reproducing itself and a reminder that most of what these cases
measure, the model already does.

## 6. Still open

- ~~`preflight.ambient_conflict` looks in `~/.claude/skills/<name>` only.~~ Closed before
  step 3; see section 7.
- The judge's calls carry no cost or token record. `judge_grading.json` holds the verdicts
  and `judged_by` and nothing else, so an iteration's real price is not recoverable from
  its artefacts, and the cost column understates it by every judging call made.

## 7. The ambient check could not see a plugin

Found while planning step 3, which asks the harness to evaluate itself: `skill-eval` is
distributed as a plugin, so the very first thing step 3 does would have tripped the
condition the check exists to catch, and the check would have said nothing.

`ambient_conflict` looked in one place, `~/.claude/skills/<name>`. A plugin's skills reach
a run the same way a user-level skill does and live nowhere near it -- on this machine,
under `~/.claude/plugins/cache/<marketplace>/<plugin>/<version>/skills/`. So the guard
against "the baseline arm has the skill too, and the flat delta you are about to read is
the skill compared with itself" was blind to the way skills are actually shipped.

Three things decided the fix.

**The manifest is the record, not the directory tree.** `~/.claude/plugins/cache` holds
versions that were installed once and superseded -- two copies of the same plugin at
different versions sat there on this machine -- and `~/.claude/plugins/marketplaces` holds
a checkout of every plugin in the catalogue, installed or not. Walking either would report
conflicts against skills that reach nothing. `installed_plugins.json` records what is
installed and where, so the check reads that and appends `skills/` to each `installPath`.

**Scope is not read, deliberately.** A plugin record carries `scope` and, for project
scope, a `projectPath`; only a project containing the run's directory actually loads. The
check ignores this and flags every installed plugin carrying the name. The asymmetry
justifies it: a false positive costs the operator a warning they can dismiss, and a false
negative costs the entire measurement while producing a number that looks fine.

**The warning had to say where.** `ambient_skill_conflict` as a bare boolean tells an
operator that something is wrong and nothing about what to do. `Preflight` now also
carries `ambient_skill_installs`, every path the name was found at, and `iterate` prints
them with the warning.

The tests that matter here are the negative ones: a plugin that carries other skills is
not a conflict, and a manifest whose shape the harness does not expect reports nothing
rather than failing the run that was asked for.
