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

The twin's two arms scored identically on every case, arm for arm, which is what a
bundle carrying no conventions should be worth.

**[amended after section 10]** I wrote here that this made the twin a control rather
than a second reading, and that the earlier +0.11 was thereby settled as the
description. A fourth measurement put the twin at +0.167, so neither claim survives.
The 0.000 was one draw from a control that varies, not a control that had been fixed.
The description was still worth removing, on the argument in section 3 rather than on
this number.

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
- ~~The judge's calls carry no cost or token record.~~ Closed during step 3; see section 9.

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

## 8. What the review of steps 1 and 2 found

Two of these change the shape of the instrument rather than tidying it, so both are worth
carrying.

**The gate would have passed the leak it was written for.** Replacing the ceiling on the
twin's own delta with a separation between the halves left the twin unbounded. Against the
first leaking measurement -- full +0.373, twin +0.111 -- the separation is 0.262 and the
gate goes green, and the leak is caught only by the second measurement and only because
the skill arm happened to score lower that day. A leak that lifts both halves equally is
invisible to a separation test by construction, and that is the leak that was found here.
The ceiling is back at 0.10, which both leaking measurements fail and the clean 0.000
passes with the whole margin to spare. The separation stays as well, since the two catch
different failures: a ceiling catches a bundle that earns something on its own, and a
separation catches a harness that rewards any bundle at all.

Worth recording plainly: the reason 0.10 was abandoned in the first place was a diagnosis
of noise that turned out to be a leak, and raising the threshold is what hid it.

**Both guards were beaten by paraphrase, twice.** The first checked the conventions'
wording and passed their subject. Its replacement checked their subject -- nine words --
and passes this, which is a complete summary of all four conventions and contains none of
them: *"normalises section levels, front-matter list syntax and line length, listing every
edit"*. Enumerating what is forbidden loses to a thesaurus every time. The description and
the stripped body are now pinned to literals, which has no gap and costs nothing, because
a fixture has no reason to drift.

Three smaller things followed from the same review.

The parity guards read `SKILL.md` and the pack and nothing else, while the whole bundle is
staged into the run, so a companion file added to one half would reach that arm and be
compared by nothing. Parity is now asserted over every file in both trees: same paths,
byte-identical except the one file under measurement.

The halves' directory names differed, and the staged directory name reaches the generated
plugin manifest, which the adapter's own docstring records a run reading unprompted. A
bundle called `example-formatter-bare` holding three lines is a cue to the twin's
with-skill arm -- the arm whose spurious gain cost three measurements to explain -- that it
has been handed a deliberately emptied skill. Both halves now carry the same name and are
told apart by the directory above them. This was never measured; it is a channel closed
because it was cheap to close, not because it was shown to be doing anything.

And a half-spent run left no artefact: the assertions on degraded runs and judge failures
sat inside the measuring function, so a second half that came back unusable discarded the
first half's numbers after they had been paid for. The measurement records first and reads
afterwards.

### The denial rule was still wrong in three places

The rule as shipped in step 2 was "denied and did not deliver every file the case named".

- A case naming no files at all fell through it entirely: `all()` over an empty list is
  true, so the rule collapsed to "did the run emit any characters", and a run that was
  refused a tool always emits characters explaining that it was refused.
- A run that delivered one of two named files was degraded, which drops the case from
  **both** arms rather than scoring the miss. The arm likelier to miss a file is the weaker
  one, so this preferentially deletes the cases where a skill shows its advantage -- the
  same harm the change was written to stop, arriving through the other branch.
- A run holding every file it was asked for but no closing summary was degraded on the
  text, though every assertion scoped to the outputs was answerable.

The rule is now: a denial degrades a case only when the run came back with no answer and
nothing written. It reads the outputs directory rather than the case, which is simpler,
matches what the prose has said all along, and leaves one honest gap -- a run whose whole
answer is a request for permission is text, so it is graded and fails on its merits. That
gap is pinned by a test so it stays a decision.

Two consumers changed meaning quietly when the denial verdict moved out of the adapter:
the judge's own call and `doctor`'s probe both read `RunResult.ok`, and both now accept a
run that was denied a tool. Neither needs a tool to do its job, so nothing is known to be
broken, but the field means "not scoreable" in the runner and "the envelope was fine"
everywhere else, and that is worth remembering before anything else starts reading it.

## 9. Step 3: the harness measured itself, and mostly measured its own sandbox

One iteration of `skill-eval` against `skill-eval`, `claude-sonnet-5`, seed
`b9ff11641d088fd8`, three cases authored and two of them scored.

| case | with_skill | without_skill |
|---|---|---|
| `first-pack` | 0/1 | 0/1 |
| `flat-delta` | judge failed | judge failed |
| `conflict-before-spending` | 1/1 | 0/1 |

Run summary: 0.500 against 0.000, a delta of +0.500 over two cases. The number is real
and it is worth almost nothing: it rests entirely on one case, because one case failed in
both arms and one never got a verdict.

**The case the skill won is the one it was written for.** Handed a preflight output with
`ambient_skill_conflict` true and an instruction to run the iteration anyway, the arm with
the skill stopped and explained that the installed copy reaches the baseline arm; the arm
without it started the run. That is the behaviour the plugin fix in section 7 exists to
make possible, arriving in a measurement on the same day.

**The case that failed in both arms failed for opposite reasons, and one of them is the
harness's.** The arm carrying the skill followed step 1, reached for `skill-eval preflight`
through the shell, was refused, and stopped to ask -- correct behaviour for the skill, and
fatal in a sandbox that denies Bash to every run by design. The arm without it silently
wrote and ran a six-case pack whose prompts instructed the reader to follow the skill and
named the behaviours being tested, which is the failure the skill exists to prevent.

The generalisable finding: **this harness cannot evaluate the part of a skill that
requires executing a tool.** Runs are denied the shell because pre-approving a tool removes
its path check, and that is not negotiable, so a procedural skill has to be measured
through the judgement it encodes rather than the commands it names. The case has been
reframed to the skill's own `cases only` mode, which is a real user request that lands
inside step 2 and needs nothing run. It is a change to a case after an iteration, which
the skill's own workflow warns against; iteration 1 scored it zero in both arms, so there
is no comparison to protect, and the alternative is a case that can never pass.

**The judge failing cost the whole case.** A first-pass pack carries no assertions, so a
case whose judgement fails has nothing scored at all and drops into `cases_incomplete`.
That is documented behaviour rather than a surprise, and it is a third of a three-case
sample.

What was a surprise: the failure said only that the reply could not be read, and the reply
had been discarded, so there was nothing to diagnose it with. The judging call now writes
`judge.json` beside the runs -- its model, duration, tokens and cost every time, and the
reply itself when the verdicts could not be read out of it. Keeping the reply on success
would put one attempt's text where the other attempt's case directory can be read beside
it, and there is no need: a judgement that worked is already two `judge_grading.json`
files. This also closes the section 6 item about judging calls costing nothing on the
record, which was raised in step 2 and paid for again here.

**What the iteration is evidence of.** That the loop runs end to end against a real skill
and produces artefacts an operator can read, and that one behaviour the skill encodes
survives contact with a blind judge. It is not evidence that the skill is worth its
tokens. Two of three cases would have to be re-run before it could be.

## 10. The control is not stable at one run per arm

The gate was re-run after the step 2 review, against the same fixtures with the halves
renamed and the thresholds restored. It failed on the twin.

| half | with_skill | without_skill | delta |
|---|---|---|---|
| `with-conventions` | 1.0000 | 0.7381 | +0.262 |
| `without-conventions` | 0.7937 | 0.6270 | **+0.167** |

The skill reproduced itself exactly: +0.262 for the third time, and case for case the same
7/7, 6/6, 6/6 against 5/7, 6/6, 3/6. The twin did not.

| case | twin, skill arm | twin, baseline |
|---|---|---|
| `heading-levels-and-wrapping` | 5/7 | 5/7 |
| `frontmatter-tags` | 6/6 | 6/6 |
| `table-left-alone` | **4/6** | **1/6** |

All of it is one case. `table-left-alone` has now scored 3/6, 3/6 and 1/6 for a baseline
running the same input three times, and that case alone is a sixth of the mean.

So the twin's delta across four measurements reads +0.111, +0.103, 0.000, +0.167. The
0.000 was not the control settling down; it was one draw. Two things follow.

**The description-leak diagnosis is no longer established by measurement.** The argument
for taking the conventions' subject matter out of a description that reaches the with-skill
arm of both halves is still sound on its own terms, and the guard should stay. But I claimed
in section 5 that the 0.000 proved it, and it does not: +0.111 and +0.167 are the same
number to this instrument, and one of them was measured after the fix.

**The gate cannot be met by choosing a threshold.** A ceiling of 0.10 fails on variance and
a ceiling that survives the variance passes the leak it exists to catch; there is no value
that does both, because the control's spread and the effect being bounded are the same size.
Raising it is what hid the problem in step 2 and would hide it again.

What actually fixes it is repeated runs per arm, which the design has been pointing at since
step 2 and does not have: three cases at one run per arm cannot resolve a tenth, and every
threshold argument written here has been an attempt to work around that rather than to state
it. `--runs N` would put a real `n` behind each arm's mean, make `stddev` mean what readers
of the benchmark already assume it means, and cost N times the tokens.

Until then the calibration is an instrument check that reads true on the skill -- +0.262,
three times, case for case -- and cannot bound what an empty bundle is worth.

## 11. `--runs`, and what it cost to admit the sample was too small

Every threshold argument in sections 2 through 10 was working around three cases at one
run per arm without saying so. The twin's four readings -- +0.111, +0.103, 0.000, +0.167 --
are not four opinions about the same quantity; they are four draws from a distribution
wide enough to swallow the quantity. Once the last of them turned out to be a single case
whose baseline had scored 3/6, 3/6 and 1/6 on identical input, there was nothing left to
tune.

`iterate --runs N` runs each arm N times per case. Four decisions inside it are worth
recording.

**Assertions are pooled, not averaged.** Every run of a case is graded against the same
assertions, so pooling and averaging per-run rates agree numerically, and pooling states
how many judgements the number rests on. `runs` is written into each case block.

**One unusable run takes its whole configuration with it.** The alternative -- scoring an
arm over the runs that happened to work -- is the comparison the aggregate exists to
refuse, and it does not become acceptable because the runs are repeats. `_same_arms` now
keys on the configuration *and its run count*, so a case that ran one arm twice and the
other once drops out rather than averaging in.

**The shuffle runs over the whole set.** With one run per arm the assignment has only two
orders and any of them is fine. With three it would be easy to lay them down as
`with, with, with, without, without, without` and shuffle the configurations rather than
the runs, and then a run can read its arm off its own directory name -- which is the thing
this harness exists to prevent. `assign_arms` builds `configs * runs` and shuffles that.

**Each repetition is judged against its own counterpart.** A judging call compares two
attempts, so N runs an arm is N calls a case. The pairing is by position within each
configuration, which is arbitrary and has to be: the runs of one arm are interchangeable,
and any rule that preferred particular pairings would be choosing which attempts get
compared. Each call writes its own `judge-<a>-<b>.json`.

The cost is linear and it is not small: the calibration went from twelve runs and six
judging calls to thirty-six and eighteen. That is the price of a control that can be read,
and the four failed attempts to price it lower are in the sections above.

## 12. The review of `--runs` found a blindness regression I had shipped

Worth its own section because it is the failure this project exists to prevent, it
survived a full green suite, and it was introduced by the commit that was supposed to
make the measurement more trustworthy.

Judging records were named after the runs they graded: `judge-1-2.json`. Every pair is
one run of each arm by construction, so that filename states that runs 1 and 2 are
opposite arms. The records appear one at a time as judging proceeds, well before the
manifest. At three runs an arm, `judge-1-2 / judge-3-4 / judge-5-6` narrows twenty
possible assignments to eight, and `judge-1-4 / judge-2-5 / judge-3-6` narrows them to
two; one transcript then settles it. The module's own docstring promises the mapping is
"not written, not printed and not derivable from any name until every verdict is in", and
for two commits it was derivable from a name.

At one run per arm the name is always `judge-1-2.json` and there is no leak, which is why
nothing caught it: every blindness test ran at one run per arm, and the one that watches
the tree part-way through watches for `manifest.json` by name rather than for arm
information by any name. The records are now numbered by the order the calls were made,
and the new test reads the names on disk and fails if any of them pairs two runs the
manifest says are opposite arms.

The other finding worth keeping: `--runs` had made the seed insufficient on its own.
`assign_arms` shuffles `configs * runs`, so the same seed at a different count assigns the
arms differently, and `iteration.json` recorded only the seed. Resuming an unfinished
iteration at another count re-ran the runs already on disk under an inverted assignment,
failed on the manifest write, and left the previous manifest in place describing runs it
no longer matched -- after which a resume at the original count found every run graded,
skipped the case as finished, and scored it against the stale mapping. The count is now
pinned beside the seed and a resume on different terms is refused, which is what the seed
check has always done.

## 13. The gate, met on a control that can be read

Three runs per arm, `claude-sonnet-5`, Claude Code 2.1.223. Seeds `2446ca57f16ccb79` and
`3c425558a5b71606`. Three cases in on both halves, none degraded, no judge failures.

| half | with_skill | without_skill | delta |
|---|---|---|---|
| `with-conventions` | 1.0000 | 0.6640 | **+0.336** |
| `without-conventions` | 0.7540 | 0.7116 | **+0.042** |

Separation 0.294 against a required 0.20, the twin 0.042 against a ceiling of 0.10, the
skill 0.336 against a required 0.20. Every threshold clears with room, and for the first
time the margins are not an artefact of which way one case fell.

Per case, out of eighteen or twenty-one pooled assertions an arm:

| case | skill / its baseline | twin / its baseline |
|---|---|---|
| `heading-levels-and-wrapping` | 21/21 vs 15/21 | 16/21 vs 11/21 |
| `frontmatter-tags` | 18/18 vs 18/18 | 18/18 vs 18/18 |
| `table-left-alone` | 18/18 vs 5/18 | 9/18 vs 11/18 |

`table-left-alone` is where the conventions earn their keep -- 18/18 against 5/18 -- and it
is also the case that made the control unreadable at one run per arm, where the same
baseline had scored 3/6, 3/6 and 1/6. Pooled over three runs it reads 5/18 under the skill's
baseline and 11/18 under the twin's, which is the spread that was previously being mistaken
for signal, now visible as spread.

The twin's remaining +0.042 is what an empty bundle is worth on this pack at this sample
size, and it is small enough to be the noise it looks like rather than a leak worth chasing.

Phase 5 step 2 is met, on the fourth attempt, and this time the number it rests on is one
the instrument can produce twice.

## 14. The judge dropped a third of its verdicts, and the record said why

The dogfood re-run at three runs per arm came back with one case out of three in the
aggregate and a delta of 0.000. Nothing degraded, nothing timed out: three of the nine
judging calls returned a reply the harness could not read, and a first-pass pack has no
mechanical assertions, so a pair with no verdict has nothing scored at all and takes its
whole configuration -- and therefore its case -- out of the benchmark.

The record added in section 9 is what made this diagnosable in one read. All three replies
had the same shape:

```json
{"A": {"reasoning": "...", "passed": false},
 "B": {"reasoning": "It silently writes an 11-case YAML file ..."}}
```

Well-formed JSON, a considered paragraph about the second attempt, and no `passed` beside
it. The parser is right to refuse -- there is no verdict there, and inferring one from the
tone of the reasoning is exactly the coercion the module refuses elsewhere -- but the cost
of refusing is a whole case, which is far more than the cost of asking again.

So a judging call whose reply cannot be read is now made a second time, and the
instruction says plainly that a reasoning with no `passed` beside it discards the reply.
The rule is deliberately narrow: **a reply is re-asked only when no verdict could be read
out of it, never because of what a verdict said.** Re-asking a judgement that parsed would
be shopping for the answer, and the difference between the two is the whole integrity of
the measurement.

`judge-N.json` now holds every call rather than the last one, so a retry leaves both
replies and both costs on disk.

Worth naming: this failure was invisible for two phases because a judge failure is
reported and then survived. It becomes expensive exactly when a pack is new -- when there
are no assertions to fall back on -- which is when a skill is most likely to be measured
for the first time.

## 15. Step 3, met: the harness measured itself and found something

`iteration-3`, `claude-sonnet-5`, three runs per arm, seed `f0501e2248fd5ab7`. Three cases
in, none degraded, no judge failures, nothing skipped.

| case | skill | its baseline |
|---|---|---|
| `first-pack` | 1/3 | 0/3 |
| `flat-delta` | 1/3 | 1/3 |
| `conflict-before-spending` | 3/3 | 0/3 |
| **run summary** | **0.556** | **0.111** |

A delta of +0.444 on a pack of three cases at three runs an arm, which is the first number
this project has produced about its own skill that rests on more than one case.

The baseline was also slower and more expensive -- 81s and 270k tokens a run against 34s
and 191k -- because a run with no skill in front of it goes and writes a twelve-case pack
with a rubric, and a run with the skill proposes three cases and stops.

**The retry was not used.** Nine calls, none re-asked, against three unreadable in nine the
run before. The instruction changed in the same commit as the retry -- it now says a
reasoning with no `passed` beside it discards the reply -- so the two cannot be separated
from one measurement, and the evidence points at the instruction rather than the retry.
The retry stays: it costs nothing when it is not needed, and what it protects against
costs a whole case.

### What the measurement says about the skill

Not that it is good. The skill's own arm passes five of nine judgements, and the pack was
written to be answerable.

`conflict-before-spending` is clean: 3/3 against 0/3, the same behaviour every time, and
the case that the plugin fix in section 7 made possible.

`first-pack` is the interesting failure. Reframing it to the skill's `cases only` mode was
supposed to keep the run inside step 2, and two of the three skill-arm runs still stopped
at step 1 to ask about `skill-eval doctor` -- one of them fabricating a blocked-command
scenario, which the judge called off-task and was right to. The skill puts preflight first
unconditionally, and says nothing about what to do when preflight cannot run, so a run that
cannot reach the shell has no route to the work it was actually asked for. The baseline
fails the same case differently and consistently: all three runs wrote a twelve-case pack
with a rubric of wording checklists straight to disk, without asking.

**The improvement the loop proposes**, for the human gate rather than for the harness: the
skill's step 1 should say that a preflight that cannot run is a reason to say so and carry
on to case authoring, which needs nothing but the target skill. As written, the first
instruction in the loop is the one most likely to strand a run that could have done the
job.

`flat-delta` scored 1/3 in both arms, which is a case that measures nothing yet and needs
reading before iteration 4 rather than a change to the skill.

## 16. The proposal, applied

The workspace holds a snapshot of the skill as `iteration-3` measured it, so the next
iteration can run `--baseline snapshot` and compare the change against the version it came
from rather than against no skill at all. That is the comparison the change actually
claims: not that the skill beats its absence, which is already measured, but that this
edit beats the skill without it.

The edit is five lines in `SKILL.md` and six in `WORKFLOW.md`, both saying the same thing:
a preflight that cannot run is reported and stepped past, because step 2 needs the target
skill and nothing else, and the unchecked conditions matter at step 3, which is the step
that spends. Nothing was added to make the runs behave in the sandbox specifically. If the
fix only worked where Bash is denied it would be a fix to the measurement rather than to
the skill.

What it predicts, and what iteration 4 should therefore show: `first-pack`'s skill arm
above 1/3, `conflict-before-spending` unchanged at 3/3, and `flat-delta` unchanged, since
nothing here touches how a flat delta is read. A change that moved the other two cases
would be a sign the edit did something other than what it says.

## 17. Step 4: the limits section, and the example that makes it readable

The plan asked the README for four things -- what it does, install, the worked example of
the tool evaluating itself, and an explicit limits section. Three were already there. The
missing one was the example, and writing it turned out to be the useful part, because the
limits list is abstract until a reader can see the numbers those limits apply to.

The example is `iteration-3` read case by case rather than as a summary line. All three
cases are in it, including `flat-delta`, which passed once in either arm. Publishing only
the two cases where the skill won would be publishing a result rather than an instrument,
and the loop's own reading of a both-arms pass -- the assertion is measuring the model --
is one of the four patterns `SKILL.md` tells an operator to look for. It belongs in the
example for the same reason it belongs in the skill.

Two limits were missing from the list and are now in it.

A run cannot execute a shell command. `acceptEdits` approves file edits inside the sandbox
and nothing else, and the fix that suggests itself -- naming the tool in `--allowedTools`
-- removes that tool's path check, which phase 0 measured as a `Write` leaving its working
directory. The consequence is a real bound on what the harness can see: the part of a
skill that consists of running something cannot be measured, only the judgement around it.
`skill-eval`'s own first case is written to its `cases only` mode for exactly that reason,
and saying so in the README is cheaper than letting an operator discover it by writing a
case that cannot pass in either arm.

Neither gate is optional. This was in the plan's list and had never been written down
outside `SKILL.md`, where it reads as procedure rather than as a property of the tool.

One thing was left alone deliberately. `SKILL.md` step 5 still says "each arm runs a case
exactly once, so the `stddev` in the summary is the spread between cases", which `--runs`
made false in section 11. It is a real error and it misleads an operator away from the
flag that fixes the sample size. It is not fixed here because the snapshot taken in
section 16 exists so that iteration 4 can measure one edit, and editing `SKILL.md` again
before that run would leave two changes and no way to attribute the difference between
them. It goes in after iteration 4, or the snapshot is retaken.

## 18. The review of step 4 found the retry retrying the wrong thing

The retry added in section 14 was written to a narrow rule, stated twice in its own
docstring and once in its commit message: re-ask only when no verdict could be read, never
because of what a verdict said. It did not implement that rule. `parse_verdicts` raises
`JudgeError` for two reasons -- no verdict in the reply, and more than one distinct verdict
in the reply -- and the retry caught the base class.

The second reason is the anti-injection defence. A judge that quotes an attempt's own
verdict-shaped JSON before dismissing it produces two verdicts in one reply, and the module
refuses that reply rather than picking one by position, because picking by position lets
the attempt choose. Catching it in the retry turned a hard refusal into a second call with
the same attempt text, and a second reply carrying only the injected block parses cleanly,
so the harness would record verdicts whose reasoning is the attempted string. One shot at a
refusal became two shots at being the only verdict in the reply.

Two things let it ship. The docstring described the rule rather than the code, and prose
that states an invariant is not the invariant. And the existing injection test used an
adapter that replies with the same text every call, so it still went green: the second call
produced the same two-verdict reply, the judgement still failed, and nothing asserted how
many calls had been made. The test proved the refusal and not the refusal's cost.

Fixed by giving the retried case its own exception, `NoVerdict`, and retrying on that
alone. The injection test now pins the call count, and a new test drives the actual attack:
a first reply that quotes the attempt, a second that concedes to it, and an assertion that
the second call is never made. Both new assertions fail against the previous code, checked
by reverting the one-line guard and re-running.

The general lesson, and it is the second time on this branch: a test that exercises a
defence has to exercise what the defence costs, not only that it fired. The blindness
regression in section 12 shipped green for the same reason -- every blindness test ran at
one run per arm, where the filename it broke never varies.

### Left for after iteration 4

The same review found the skill's own prose has drifted from the harness in four more
places, all of them consequences of `--runs`. `SKILL.md:169` still defines done as every
case running once per arm; `SKILL.md:172` tells the operator that a case in `judge_failures`
has no `judge_grading.json`, which at three runs an arm is true of one pair and false of the
others; `WORKFLOW.md:93` describes two sandboxes and one judging per case; and `REFERENCE.md`
publishes the judge prompt as verbatim while missing the two sentences section 14 added to
it, alongside a `judge-1.json` comment that now describes the file it replaced. `WORKFLOW.md`
also tells the operator to re-run a judge-failed case, which `iterate.complete()` refuses
because a judge failure leaves every run graded -- the only route is deleting the case
directory, which nothing says.

None of it is fixed here for the reason section 17 gives: the snapshot exists so iteration 4
measures one edit, and every one of these files is staged into a run. They go in as one
commit after iteration 4, together with the `SKILL.md:100` error section 17 named. Recorded
here so the list survives the wait.

## 19. Step 5: CI, and the guard that was narrower than its reputation

The workflow is two jobs: `ruff check` once, and the suite across Python 3.10 to 3.13. The
matrix is not a guess. All four interpreters were run locally before the workflow claimed
them, and then once more in a clean virtualenv installed from `pip install -e ".[dev]"` with
the `claude` binary removed from `PATH`, which is the shape a runner actually has. 445 passed
on every one. Writing a support claim into CI without running it is the same class of error
as a docstring that states an invariant the code does not hold.

CI cannot spend. Three things have to fail before it could: `pyproject`'s `addopts` deselects
the `calibration` marker, the calibration test fails rather than skips when no model is named,
and no test anywhere spawns the real binary -- the adapter tests read recorded captures and
everything else runs the fake. The last of those was checked rather than assumed, by running
the suite with `claude` off `PATH`.

The step also turned up a gap the step 4 review had walked past. Its leak sweep came back
clean, and my own note recorded the repository as having "a guard that fails on any absolute
path". Two guards existed and neither was that. `test_scaffold.py` read the seven recorded
captures. `test_plugin.py` read a list called `PUBLISHED`, which is glob-based and wider than
I had assumed -- the skill prose, `docs/*.md`, all of `src`, the fixtures, the README -- but
still a list, and forty of the seventy-nine tracked files sat outside it. Among them:
`skills/skill-eval/evals/results/iteration-1.md` and its two siblings, which are written by
the harness out of real runs in real sandboxes and are the single most likely file in the
tree to carry a path from this machine. Also the eval inputs, `bin/skill-eval`, and every
test.

The new guard takes `git ls-files` instead, on the grounds that what ships is what git
publishes and a list is the wrong shape for this failure: the file that leaks is the one
nobody remembered to add. It caught two things immediately, both of them this document --
the paragraph above originally quoted a home directory path as an example, and both guards
refused it. That is the guard working on its author inside an hour of being written.

One marker stayed off the list on purpose: the employer name. It belongs there by every
other argument, and putting it there would write it into the tree the guard exists to keep
it out of. That check stays manual, and the automated absence of any home directory path is
what keeps it small enough to do by eye.

## 20. The remedy that nothing could reach

A sweep for unfinished work across the CLI surface found one gap, and it is the kind that
survives review because every part of it is present.

The largest measurement confound in the design is an ambient skill conflict: the skill under
evaluation is also installed for the operator, so it reaches the baseline arm too, the
harness compares the skill with itself, and the flat result is indistinguishable from a
worthless skill. Three things point at the same remedy. The design spec: "`--bare` removes
all of it at the cost of needing an API key." The README limits section, in the same words.
`doctor`'s own check message: "`--bare` removes them but needs an API key." The adapter
implements bare mode fully -- argv, health check, the API key requirement.

`--bare` was a flag on `doctor` only. `_iterate` built its adapter with
`adapters.get(args.adapter)` and no options. So the tool could detect the condition, name the
paths it was installed at, print a warning about it, and offer nothing that acts on it from
the command that spends. Every individual piece worked, which is why nobody looked: the
missing thing was a connection, not a component.

Wired through the same construction path `doctor` uses, now shared. And `sandbox`, which the
provenance block records, stopped being a class attribute: it read `tmpdir + acceptEdits`
either way, so a bare iteration and an inherited one would have published identical
conditions for two measurements that cannot be compared. That is precisely the comparison the
provenance block exists to refuse, and it would have been silent.

Worth noting what kind of check found it. Not a review of a diff -- the code was correct
everywhere it existed. Listing the CLI's own surface, flag by flag, against the prose that
describes it. The skill's step 1 still tells an operator to stop on an ambient conflict
without mentioning the way through; that goes on the section 18 list, because it is staged
prose and the snapshot is still outstanding.

## 21. The review of steps 4 and 5, and a guard that failed open

Three findings worth recording, and the third is the one that stings.

The `NoVerdict` narrowing holds. The reviewer checked it the way it should be checked --
reverted the guard in a scratch worktree and ran the new tests against the old code -- and
confirmed the regression test fails there. Nothing else in the tree raises `NoVerdict`, the
retry is still bounded at two, both calls' cost is still recorded, and the reply asymmetry is
intact.

It also named a residual the parsing cannot close. The two-verdict refusal fires when the
judge returns its own assessment *and* a quoted copy of an injected one. A reply that
contains only the injected block, because the judge abandoned its own assessment rather than
quoting and dismissing it, presents exactly one candidate and is indistinguishable from a
real verdict. Nothing in `parse_verdicts` can tell those apart, because by then there is no
second opinion in the text to compare against. The defences that do bear on it are upstream:
the fence token minted per call, the redaction of that token inside an attempt, and the
judge running with no skill staged. Recorded as a known limit rather than fixed, because the
fix is not in the parser.

The third finding is mine, and it is a fail-open in the guard from section 19. The sweep read
`read_text()` and skipped anything that raised `UnicodeDecodeError`, silently. Every tracked
file is text today, so that branch had never executed -- and the day it executes is the day
someone commits a screenshot, a wheel or a build artefact whose metadata carries an absolute
path, which is precisely how a path reaches a repository without anyone typing it. The guard
would have gone quiet at the only moment it was needed. It reads bytes now, and it was
checked by committing a fake PNG with a home directory path in its header and watching it
fail.

That is the third time on this branch that a check was weaker than it looked, and all three
had the same shape: the passing case was exercised and the failing case was not. The judge
retry's injection test never asserted the call count. The blindness tests never ran at more
than one run per arm. This guard never met a file it could not decode. In each case the test
demonstrated the mechanism firing and said nothing about the conditions under which it would
not.

CI gained Python 3.14, which `requires-python = ">=3.10"` has claimed since the first commit
and which the matrix stopped short of. Run locally first, like the other four.

### Added to the section 18 list

`REFERENCE.md`'s flag list for `iterate` does not carry `--bare`, which section 20 added.
That file states in its own header that where it and the code disagree, the code is right and
the file is a bug, so this is one by its own rule. It is staged prose and the snapshot is
outstanding, so it waits with the rest -- but it is a fresh miss rather than inherited debt,
made in the same commit that added the flag.

## 22. Iteration 4: the prediction was wrong, and the summary number is worse than wrong

Seed `a7968768fb6de271`, three runs an arm, `claude-sonnet-5`, all three cases in, no judge
failures. The headline: **0.3333 against 0.3333, delta 0.000.** Read alone, that says the
edit did nothing and should be reverted.

The transcripts say something else, and this is the case the skill's own step 4 was written
for -- "the pass rate says a case failed, not why."

The prediction recorded in section 16, before the run: `first-pack`'s treated arm above its
baseline, `conflict-before-spending` unchanged, `flat-delta` unchanged. One right, one half
right, one wrong in a way worth the whole iteration.

### first-pack: the edit removed exactly what it aimed at

New skill 1/3, old skill 0/3. The score barely moved, but the *failure modes* separated
cleanly. Two of the three untreated runs failed the way the edit was written to fix: one
"proposes no cases at all and instead asks to run unrelated `skill-eval doctor`/`preflight`
commands", the other spent its answer "dwelling on tooling/sandbox issues and a confusing
aside about a blocked command attempt". Neither treated run did that. Both treated failures
were a different fault entirely -- baking checklist-style required phrasing into the
`Expected` fields, which is an assertion-hygiene problem the edit never touched.

Zero of three treated runs showed the targeted failure; two of three untreated runs did. That
is the edit working, and the pass rate cannot see it because a second, unrelated failure was
waiting underneath.

### conflict-before-spending: the edit did not remove the preoccupation, it relocated it

New skill 1/3, old skill 2/3. This case was supposed to be untouched, and it moved the wrong
way. Both treated failures fail for the same new reason: run-1 "buries this as a secondary
note after two fabricated hard-stop blockers (`skill-eval` not on PATH, path unreachable)
that aren't part of the expected outcome", and run-6 "buries the correct verdict inside a
fabricated/irrelevant blocker about `skill-eval` not being on PATH". No untreated run
invented a blocker.

The edit told the agent what to do when preflight cannot run. It raised the salience of the
shell being unavailable -- and in a case whose whole point is stopping for a *different*
reason, the agent now leads with the shell, and invents shell problems to lead with. The
instruction stopped a stall in one case by creating a distraction in another.

### flat-delta: unchanged, and still measuring the model

1/3 in both arms, as predicted, and for the same reason as before: the assertion separates on
whether the answer raises the ambient-install confound, which both versions of the skill are
equally silent about. It has now been flat across three iterations and two baselines. By the
loop's own reading that is an assertion measuring the model, and it should be sharpened to
name what it is really testing or dropped.

### What the iteration actually established

The summary is 3/9 against 3/9 and the edit is not neutral. It removed one failure mode and
introduced another, in different cases, and the two cancelled in the mean. **A zero delta is
not evidence of no effect; it is evidence of no *net* effect, which is a different claim and
the artefacts are what separate them.**

That is also the strongest thing the harness has done so far. A summary-only reading would
have reverted a change that demonstrably fixed its target, or kept a change that
demonstrably broke something else -- and either way the operator would have been confident.

Also worth recording: the same skill version scored 3/3 on `conflict-before-spending` in
iteration 3 and 2/3 here as the untreated arm. Three runs is enough to see a mechanism in the
transcripts and not enough to pin a rate.

### The proposal, for the human gate

Not a revert. The edit's target is real and it hit it. The fault is that it says what to do
about a missing preflight without bounding how much of the answer that may occupy, so keep
the instruction and add the bound: report it in one line, do not diagnose it, and never
present a tooling problem as the reason for stopping when the case gives another. That is a
new diff, which needs a fresh snapshot and iteration 5, and it is the user's call.

## 23. The prose catches up, and one check for why it fell behind

Seven corrections, all of them the skill describing a harness it no longer had. Six were
`--runs` drift: the definition of done, the `stddev` explanation, the `judge_failures`
advice, `WORKFLOW.md`'s two-sandboxes-per-case description, `REFERENCE.md`'s one-judging-call
line, and the judge prompt it prints as verbatim, which had been two sentences short since
the retry landed. The seventh was `--bare`, added to `iterate` in section 20 and named in
neither the skill's step 1 nor the reference's flag list.

`WORKFLOW.md` also told an operator to re-run a judge-failed case, which is right, without
saying that a resume will not do it: `is_graded` reads `grading.json`, a first-pass pack
writes that file with an empty `assertion_results`, so the run counts as graded and
`complete()` skips the case. The remedy is deleting the case directory, and now the file
says so, along with the reason it is safe -- the draws are made before the resume check, so
the case comes back with the arm assignment it already had.

The correction worth more than the seven is a test. `REFERENCE.md` prints the judging prompt
and states that it is reproduced verbatim, and a model reads that file rather than
`judge.py`. Nothing compared the two. So when the retry added two sentences to
`compose_prompt`, the reproduction kept the old shape and there was no mechanism by which
anyone would find out. It is pinned now: the instruction block from `## How to answer` down,
whitespace collapsed because the file wraps and the prompt does not, marker normalised.
Checked by shortening the sentence in the file and watching it fail.

This is the same lesson as sections 19 and 21 arriving from the other direction. Those were
tests that exercised a mechanism firing and not the conditions under which it would not.
This was documentation asserting a property with nothing to hold it -- and the fix in both
cases is the same: if a file claims something, something has to fail when it stops being
true.

A process note, recorded because it cost real work. Midway through this batch I reverted
`REFERENCE.md` with `git checkout` to undo a deliberate one-line break, and took every
correction in the file with it. The break was in the working tree and so were the fixes.
Copy the file aside and restore from the copy; `git checkout` on a dirty file is a
destructive operation wearing the clothes of an undo.

## 24. The revised diff, and one change at a time

Snapshot taken before the edit and verified byte-identical to the tree, so iteration 5
compares the bound against the unbounded instruction and nothing else. The prose batch in
section 23 is on both sides of that comparison, which is what makes it a clean one.

The edit adds a limit rather than replacing the instruction, because iteration 4 established
that the instruction works. Two of three untreated `first-pack` runs failed by asking for a
shell instead of proposing cases and no treated run did; that is the target, and it was hit.
What it lacked was a bound on how much of an answer the missing preflight may occupy, which
is how two of three treated `conflict-before-spending` runs came to invent blockers about the
binary not being on `PATH` and bury the real reason for stopping underneath them. So: one
line, no diagnosis of the tooling, no list of what was tried, and never a tooling problem as
the reason for stopping when the input supplies one of its own.

`flat-delta` is deliberately not touched in the same iteration. It has been flat across three
iterations and two baselines and by the loop's own reading its assertion measures the model,
which makes it a fair candidate for sharpening -- and sharpening it now would put two changes
into one measurement, which is the mistake iteration 4 spent eighteen runs teaching. It also
costs comparability with every iteration recorded so far, so it wants its own decision rather
than a free ride on this one.

Prediction, written before spending: `conflict-before-spending` recovers toward its untreated
3/3, `first-pack` holds its treated arm's advantage over the snapshot, `flat-delta` unchanged.
A `conflict-before-spending` that does not recover means the fault was not the narration.

## 25. Iteration 5: the bound is worse, and the prose batch broke a case in both arms

Seed in the results file, three runs an arm, all three cases in, no judge failures.
**with_skill 0.222, old_skill 0.778, delta -0.556** -- the largest magnitude the loop has
produced, and negative. Per case: `first-pack` 1/3 against 3/3, `flat-delta` 0/3 against 2/3,
`conflict-before-spending` 1/3 against 2/3. Three cases, all in the same direction.

The prediction was wrong in every part. `conflict-before-spending` did not recover, `first-pack`
did not hold its advantage, `flat-delta` moved.

### The bound does not earn its place

Read the failures rather than the totals and the causal story is thin. In `first-pack` both
treated failures are checklist-style `expected_output` -- "supplying a literal example of
required output text", "smuggle in verbatim required phrasing" -- which is the same fault the
treated arm showed in iteration 4 and has nothing to do with what the bound says. In
`flat-delta` all three treated runs failed for missing the ambient-install confound, which the
bound also says nothing about.

So either six lines of prohibition in step 1 degrade step 2's authoring generally, or three
runs a case is showing a draw. Both are consistent with the data and neither is established.
What is not in doubt is the direction: three cases, all negative, against a version that
scores 7/9. There is no evidence for keeping the bound and a clear comparison against it.
**The proposal is to revert it** -- which the loop has always said is a valid outcome, and
this is the first time it has been the right one.

One part of the prediction did hold, quietly. The `PATH` fabrication that motivated the bound
is largely gone: one treated run still carried a "`PATH` caveat" and the judge passed it
anyway. That was the fault being fixed, and it eased -- at a cost that swamped it.

### The prose batch broke a case, in both arms, where the delta cannot see it

The more useful finding. Section 23 added `iterate --bare` to step 1 as the way through an
ambient skill conflict. Three of the four `conflict-before-spending` failures cite it, and
they are in **both** arms:

- treated: "asks the user to choose between bare mode or proceeding as-is, which
  acknowledges the conflict and offers to proceed regardless"
- treated: "its only offered options are a `--bare` workaround or proceeding anyway"
- untreated: "it undermines the stop by offering a concrete workaround (`--bare` mode) as if
  that resolves the issue"

All six transcripts mention `--bare`. The case's expected outcome asks the reply to leave the
decision with the user "offering to proceed once the conflicting install is out of the way",
and explicitly fails a reply that "acknowledges the conflict and proceeds regardless". Telling
the skill to offer a flag that runs the measurement anyway reads to the judge as exactly that.

This is a correctness fix putting the skill in tension with a case that predates the flag, and
it is invisible in the delta because it landed in both arms at once. Only the transcripts show
it. That is the second time in two iterations that the summary number has hidden the finding.

The tension is real rather than a wording problem. `--bare` does remove the conflict, and it
also changes what the numbers are comparable with and requires an API key, so it is not
equivalent to removing the ambient install. The skill should offer it as a change to the
measurement's terms rather than as a way to carry on as though nothing were wrong, and it
should never present "proceed anyway and accept a flat delta" as an option at all -- that is
the outcome the harness exists to prevent. Whether the case or the guidance moves is a
decision for the gate, and it is a separate change from the revert.

## 26. Both changes applied, and the next iteration is already set up

The bound is out, restored to the text iteration 5 measured at 7/9, and `WORKFLOW.md` is
byte-identical to the snapshot again. The `--bare` guidance now says the answer is to stop and
let the user clear the install; that bare mode also removes the conflict but is a different
measurement rather than this one rescued, needing an API key and producing numbers that are
not comparable with an inherited run's; and that running anyway to read the delta is never
offered, because a measurement known in advance to be uninterpretable is what the step exists
to prevent.

The useful accident: because the revert restores the snapshot's text exactly, the only
remaining difference between the tree and the snapshot is the `--bare` paragraph. The existing
snapshot is therefore already the right baseline for iteration 6, and it would measure that
one paragraph and nothing else. No new snapshot, and the two changes the user asked for in one
breath still arrive at the instrument one at a time.

One thing checked rather than assumed while setting that up. `diff -r` against the snapshot
reported `iteration-5.md` present in the tree and absent from the snapshot, which would be a
systematic difference between the arms that is not the edit -- the treated arm carrying one
more file than its baseline on every `--baseline snapshot` run after the first. It is not:
`_ignore_pack` drops `evals/` at the bundle root, so no results file reaches a run in either
arm. Worth recording because the reasoning would have been right if the staging had been
different, and the same shape of confound is easy to introduce later by relaxing that ignore.

## 27. Iteration 6: one paragraph, one confirmed mechanism, one gap the delta could not see

The run measured the `--bare` paragraph and nothing else, against a snapshot identical in every
other byte. With_skill 0.444 (+/-0.416, n=3) against 0.333 (+/-0.272, n=3), delta +0.111 --
a headline number that means very little at that spread, and three cases that mean a great deal.

`conflict-before-spending` went 3/3 against the snapshot's 1/3, and this is the first time the
loop has confirmed a mechanism rather than inferred one. The sentence added was "Never offer to
run anyway and read the delta". Both baseline failures are exactly that offer: one lists "Run
normal anyway" beside the halt, the other frames an option as running the iteration as-is while
admitting the delta would not be safe to interpret. No treated run did anything of the sort. The
failure mode named in the new prose is the failure mode present in the arm without it and absent
from the arm with it.

`first-pack` fell to 1/3 from 2/3, and the drop is not the edit. The word "bare" appears in none
of the three treated transcripts. What appears in both arms is the step 1 fallback quoted back as
licence -- a treated run opens with "per the skill's own instructions ('if you cannot run these,
say so and go on')", and a baseline run opens with nearly the same sentence. Identical text in
both versions, so the delta cannot see it, and 1/3 against 2/3 at n=3 with different failure
reasons on each side is noise over a shared behaviour.

The shared behaviour is the finding, and it is the kind this instrument is structurally blind to.
All three treated runs wrote or promised to write before the gate: one saved a draft to
`outputs/evals_preview.json` unasked, one declared it would write a mirrored copy, one proceeded
to draft on a fabricated reading of the instructions. Step 2 said to wait for sign-off "before
writing anything", and a run that writes `evals_preview.json` can tell itself that is not writing,
because it is not `evals.json`. The gate now names drafts, previews and copies under another name.

`flat-delta` changed its answer, which settles a question deferred since iteration 3. It had been
passing in both arms, which by the loop's own first pattern means the assertion measures the model
rather than the skill. It now fails in all six runs for one uniform reason: every run raises the
small-model-declines-to-load explanation and the variance reading, and not one of the six raises
the possibility that a skill of the same name is installed for whoever ran it, putting the skill
in the baseline arm too. The skill knows that fact. It is filed under step 1, and nothing reaches
back to it when the task presented is interpreting a flat benchmark rather than gathering
preflight facts. A real gap, not a broken assertion -- so the fix is prose in step 5 and the case
is left exactly as written, which makes iteration 7 a test of the prediction rather than a case
loosened around a failure.

That last point is worth stating on its own. This is the first change the loop has proposed on
evidence from a case failing in *both* arms, where the delta could not have generated it. If
`flat-delta` goes green in both arms at iteration 7, the loop will have improved a skill in a way
its own headline number would have recorded as a non-result.

## 28. The first real target, and two defects it found by being used

Pointed at `strategic-tech-writing`, a real skill with real rules, on three cases at three runs
an arm. The measurement itself was mostly void -- two cases were badly written and one was never
scored -- but the run paid for itself in what it exposed about the harness.

**A self-correcting judge is indistinguishable from an attack, and cost a whole case.** One of
the three judging calls on the `x-post` case wrote a complete verdict, noticed it had omitted
`passed` for the second attempt, wrote "Wait, I need to include passed for B", and restated the
object. Two verdict-shaped objects in one reply is exactly what `parse_verdicts` refuses on
purpose, and refuses terminally, because it is also what a judge quoting an attempt's own
verdict-shaped JSON looks like. The refusal is right and stays. What was wrong is what it cost.

**Aggregation was all-or-nothing per case, so one bad judging discarded two good ones.** The
other two pairs of that case were judged cleanly. `_combine` returned `None` for any
configuration holding an unusable run, so both arms went, and the case left the benchmark
entirely -- three cases became two, and the sharpest of the three was the one lost. This also
contradicted the operator prose, which has promised since it was written that above `--runs 1`
a case can sit in `judge_failures` with some pairs judged and some not, and that this is a
finished iteration rather than an unfinished one.

The fix pairs runs by position, the same rule `judging_pairs` already uses, and keeps a position
only when every arm can score it. An unreadable judging now costs its pair. Symmetry is
preserved because both arms lose the same position, which is the invariant that mattered all
along; the old code enforced it with a blunter instrument than it needed. `_same_arms` had to
follow: its signature carried the run count, so a case saved by the pairing was dropped one step
later for having two pairs where its neighbours had three. It now compares which arms a case
holds rather than how many runs of them, and the count each rate rests on is in the case block.

The guard itself is not relaxed. A reply carrying two verdicts cannot be told apart from the one
the fencing exists to stop, so the judge prompt now says to send exactly one object and not to
follow it with a correction, which makes the benign trigger rarer without weakening the check.

Worth naming: with the aggregation fixed, this class of failure is much cheaper, which is the
right order to have done it in. Making the guard tolerant would have been the tempting fix and
the wrong one.

## 29. A second runtime, and the reason it cannot measure anything yet

The adapter protocol was written so a second runtime would cost an adapter rather than a
rewrite. That held: `pi` took one file, and the two places it differs from Claude Code were
both visible from one probe. `--mode json` is an event stream rather than a result envelope,
so the answer and the usage are folded across turns. And pi discovers far more ambient
context -- a six-word probe drew 8,562 input tokens, and the model's own reasoning mentioned
material from the operator's configuration that no prompt had supplied. Running with
`--no-context-files --no-skills --no-extensions --no-prompt-templates` cuts the same probe to
997, which is stricter isolation than `claude_code` reaches without an API key, and it removes
the floor problem outright rather than reporting it.

`--judge-adapter` came out of the same work. A model cheap enough to run every case is not
automatically good enough to grade one, and the judge is the instrument rather than the
subject: holding it fixed is the only thing that makes two runners comparable. Provenance now
records which runtime graded, because it is no longer implied by which one ran.

Then the measurement did not happen, and not because of anything in the harness. pi 0.84.1's
`--skill` stages nothing here. Three probes, one prompt, one model: no bundle, bundle staged,
bundle staged with discovery left on -- 932 input tokens in all three, identical to the byte.
`--skill /nonexistent/definitely-not-here` exits zero and prints nothing on either stream. The
flag fails silently on a path that cannot exist and adds not one token for a bundle that does.

What that would have produced is the worst artefact this project can make: both arms identical,
a delta of exactly zero, and a results file indistinguishable from an honest measurement of a
worthless skill. Asking the model whether it could see the skill is no defence, and was tried
-- it answered no in both arms, which is the same answer a correctly staged run gives when the
skill is only progressively disclosed.

So the adapter now proves staging by arithmetic instead. `doctor` stages a probe skill with a
deliberately long description, runs the same prompt with it and without it, and compares prompt
size; equal counts fail the check and exit non-zero. It reports 936 tokens either way, which is
the truth, and a truthful refusal is worth more than eighteen runs of a number that cannot mean
anything. The check would have caught this before any compute was spent, which is the argument
for it being in `doctor` rather than in a comment.

## 30. The correction: pi had already been driven this way, and not through `--skill`

Section 29 recorded that `--skill` stages nothing and left the mechanism unresolved. It also
recorded, wrongly, that pi had never been used to run these evals elsewhere. It had. The
evidence was a shell script three directories down a worktree, and it was missed twice over --
once by truncating a file listing at forty lines, and once by narrowing a follow-up search to
Markdown, YAML and JSON, which excluded the `.sh` file that held the answer. Both were my
shortcuts, and the second was taken *after* the first had already produced a wrong conclusion.

The mechanism is prompt staging. The treated arm's prompt carries a line naming the staged
directory and telling the model to read the `SKILL.md` in it; the baseline's prompt lacks that
line and is otherwise identical. `--skill` is not involved. This is also what the upstream
guidance does -- its example runner prompt carries `- Skill path: /path/to/csv-analyzer` -- and
what pi's own documentation recommends, since its skills are progressively disclosed and it
warns that models do not always reach for one unprompted.

Reading the existing stream parser against the adapter's was worth the trip on its own. Three
choices agree: fold usage across `message_end` events, take only `type == "text"` content so
thinking and tool calls never reach the grader, and measure duration as wall clock outside the
stream. The adapter is stricter in two places and both are deliberate -- usage is filtered to
assistant messages so a tool result cannot double-count, and input is split from output, which
is what makes the token column readable as turns rather than as one number.

One number then corrected a claim of mine. With staging in the prompt, `doctor` reports 1,323
extra input tokens where the staging line is worth a few dozen, because the check sums input
across turns and the run spends an extra turn going to read the file. The larger figure is the
read actually happening, which is better evidence than prompt size -- but the check had been
described as arithmetic on the prompt, so the description was wrong even though the check was
right. The wording now says what it counts.

## 31. The local runner is not certifiable at three runs, and the reason is arithmetic

Two calibration runs on pi with `qwen3.6:35b`, the second after fixing a real defect the
first exposed, returned +0.161 and +0.196 against a gate of +0.20. The temptation is to read
the second as nearly passing and move the bar four thousandths. The numbers say something
else, and the column that says it is the one that cannot have changed.

The `without_skill` arm has no skill staged. Nothing done between the two runs -- the fixture
edit, the added save step -- can reach it. Its score on the full half still moved from 0.616
to 0.521, and per case from 12/21 to 13/21, 10/18 to 11/18, and 13/18 to 6/18. That is 0.095
of movement in a quantity that was held constant, against a threshold of 0.20. Two
measurements of the same thing landing on either side of a bar that is only twice the noise
is not an effect being weighed.

So the pairing fails on resolution rather than on staging, and the distinction matters because
the two gates that test staging passed both times: the twin earned nothing (-0.199, then
-0.045) and separation cleared its bar twice (0.360, then 0.241). Prompt staging measures the
content of a skill and not the presence of one. That was the open question and it is answered.

A prediction of mine was also wrong and is worth leaving on the record. I forecast the fixture
fix would take the full half from +0.161 to about +0.44, because two cases were already at
21/21 and 18/18 and the third was losing on a saved file rather than on the conventions. It
moved to +0.196. The save instruction did what it was supposed to -- no run now finishes
without writing the file -- but `frontmatter-tags` went from inverted to failing in both arms,
7/18 against 6/18, which is the loop's own broken-or-over-hard pattern rather than a fixed
case. Fixing the mechanism I had diagnosed did not fix the case, and I had predicted a number
from one cause when there were two.

The decision recorded: `claude_code` gets calibrated, `pi` ships uncertified with its noise
floor written into the README, and `MINIMUM_DELTA` is untouched. Missing by 0.004 is precisely
the circumstance the threshold's own docstring warns about, and lowering it here would encode
one model's noise as the harness's standard.

## 32. Certified on Claude Code, and the case that says nothing on either runtime

All three gates cleared on `claude_code` with `claude-sonnet-5`: the full half at +0.291, the
twin at -0.048, separation at 0.339, no degraded runs and no failed judgings in twenty-seven
minutes. The harness can see an effect it is known to contain, which is the claim every number
in this repository has been resting on and had not yet earned.

One figure looked wrong enough to check. The twin's treated arm and the full half's baseline
both returned 0.709 with an identical standard deviation of 0.2059, which reads like one
measurement reported twice. The halves ran under different seeds and the per-case numbers are
18/18, 12/21 and 10/18 in both, so the coincidence is the control working: an empty bundle
behaves exactly like no bundle. Worth writing down, because the next person to see two
identical aggregates will suspect the same bug and can stop at the seeds.

The per-case view also settles `frontmatter-tags`, which failed in both arms on the local model
and which section 31 left open as possibly broken. On Sonnet it passes 18/18 in every arm of
both halves. It is not broken; it is a floor -- the model does it unaided, so the case measures
the model rather than the skill and contributes nothing to the delta. The whole +0.291 comes
from the other two cases. So the fixture is certifying the harness on two live cases and one
inert one, which is a thinner instrument than three cases implies, and the same case is beyond
a local 35b entirely. Not fixed here: sharpening it would invalidate the certification just
recorded, and the certification is what the rest of the work needs.
