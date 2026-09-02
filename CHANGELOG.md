# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Fixed

- A judging that fails while reading the attempts back is labelled `attempts:`
  rather than `adapter:`. The adapter has not been called at that point, and the
  old label sent the operator to `doctor` for a fault on the local disk that
  doctor cannot see.
- An adapter's bare mode is an explicit capability (`supports_bare`) checked
  before construction, so a genuine `TypeError` raised inside a constructor
  propagates as itself instead of being reported as a missing bare mode.

### Added

- `doctor` reports whether `skill-eval` is reachable by name, so a regression in
  the plugin's `bin/`-on-PATH behaviour is diagnosable rather than silent. The
  check never fails the command: run from a checkout, the harness is reachable
  by path alone.
- Repository scaffold, packaging metadata and test harness.
- Phase 0 runtime findings and Claude Code response fixtures under `tests/fixtures/`.
  Each capture records the invocation that produced it, and a test asserts that no
  capture carries a path from the machine it was taken on.
- Deterministic core: `evalpack`, `preflight`, `workspace`, `grade`, `benchmark`
  and `report`, with no model in the loop and no runtime dependencies.
- `skill-eval preflight`, `skill-eval validate` and `skill-eval snapshot`.
- `workspace.write_manifest` refuses to record which run held which arm until every
  run in the case has been graded, so the blindness the design claims is enforced by
  the harness rather than asserted in prose.
- Aggregation names cases that never completed under `cases_incomplete` and leaves
  them out of the statistics, rather than scoring them as runs that passed nothing.
  A case is complete only when every arm its manifest declares produced assertions,
  so a half-finished case cannot contribute a one-armed delta.
- The staged skill copy excludes the target's `evals/` directory. The pack holds
  every assertion string and the expected output, so staging it would hand the
  with-skill arm the answer key.
- Output collection takes only files a run genuinely produced: not a symlink, not a
  replaced `outputs/` directory, and not a hardlink, none of which the run wrote.
- Staging drops any link that resolves outside the tree it was copied from, strips
  only the bundle's top-level `evals/`, and normalises timestamps so the current
  skill cannot be told from its snapshot by mtime.
- A delta is reported only between two statistics drawn from the same number of
  runs, and every stat block carries its `n`.
- A prohibition is never recorded as passed on a file the grader could not read.
- Adapters: the `Adapter` protocol with `RunSpec`, `RunResult` and `Health`, a registry,
  a fake runtime for testing the loop with no tokens, and Claude Code via `claude -p`.
- `skill-eval doctor`, which reports the binary, version, authentication and — given a
  model — whether the fields the harness reads are still in the response. It reads whether
  the runtime is logged in and nothing about who as, because doctor output gets pasted
  into issues.
- The environment a run receives is allowlisted rather than inherited, so a case cannot
  reach the caller's tokens and cloud credentials.
- `runner.execute`, which stages a sandbox, spawns one run and always leaves
  `transcript.md`, `outputs/` and `timing.json` behind. A run that times out, exits
  non-zero or is denied a tool is written down as failed rather than raised past the case.
- Every prompt carries the same closing instruction naming `./outputs/`, and files left
  outside it are recorded as `stray_files` rather than silently uncollected.
- The staged bundle reaches the run through `--plugin-dir`, verified by a capture pair;
  see `docs/phase-2-findings.md`.
- Aggregation refuses to score a run the runner wrote down as failed. A timed-out arm
  otherwise contributed a near-zero pass rate, a duration equal to the timeout and no
  tokens, publishing the skill as worse, slower and cheaper on the strength of a run that
  never happened.
- A prohibition is not passed over a run that produced nothing to search, so a dead run
  scores zero rather than scoring higher the more prohibitions the case author wrote.
- Runs are recorded, never fabricated: a timeout reports no duration rather than the
  timeout value, runtime output goes to `runtime.log` where the grader does not look, a
  non-zero exit reports its code and keeps stderr, and a run that stopped short of its own
  answer is a failure rather than a low score.
- The recorded model is the one that did the work rather than whichever key `modelUsage`
  listed first, and any exception from staging or the adapter is written down rather than
  raised past the case.
- The environment allowlist names variables one at a time: the `ANTHROPIC_*` family
  includes variables that silently rebind the model, which is what always passing
  `--model` exists to prevent.
- A re-run clears its directory first, so it cannot be credited with the previous
  attempt's outputs or satisfy the manifest gate with the previous attempt's grading.
- Output that could not be collected is named, and so is an `outputs/` directory that a
  run replaced, rather than reading as a run that produced nothing.
- `doctor` names the user-level skills, settings and instruction files that reach both
  arms, and `preflight` reports `ambient_skill_conflict` when a skill of the target's name
  is installed for the user — the case where the baseline arm has the skill too and the
  harness compares the skill with itself. `doctor --bare` checks the isolated mode, which
  removes all of it but needs an API key.
- The blind judge: two attempts labelled A and B, in an order drawn independently of the
  arm assignment, so a judge's positional bias falls on both arms equally rather than on the
  skill. The property is held by a test over whole iterations, since two generators do not
  produce it on their own — consecutive draws from one are uncorrelated too — and the way it
  actually breaks is a later change wiring the label to the arm.
- The judge is shown the files an attempt produced as well as its answer, verbatim. A
  headless transcript is one sentence about having written a file, so a judge given only
  transcripts would grade two identical strings; see `docs/phase-3-findings.md`.
- A verdict the harness cannot read is a failed judgement, not a failed run. Coercing an
  unparseable reply to `passed: false` would score the run on the judge's formatting, and
  the arm carrying a skill writes the longer answer.
- `skill-eval iterate`, which runs every case in both arms, grades, judges and publishes in
  one call. Intermediate state is the only thing the operator could observe, and there is
  nothing to observe if it never exists.
- A case that completed and was not degraded is skipped rather than re-run, so a partial
  iteration resumes and a degraded one is retried; both generators are still drawn for a
  skipped case, so it keeps its position in each stream. The seed is minted once per
  iteration and persisted, because a resumed call that minted a fresh one published a seed
  that reproduced none of the arms already on disk.
- A case with a failed run is degraded: it is left out of the aggregate and not judged, since
  the tokens would buy a verdict on a run that did not happen. `provenance.cases_degraded` is
  read back from the tree rather than accumulated in the loop, so a resumed call cannot
  publish `none` over an iteration that degraded a case on an earlier pass.
- `skill-eval feedback`, which records the user's notes on an iteration verbatim.
- The harness's only write path into the target skill is `evals/results/`, enforced by
  resolving the path rather than by convention — including the case where that directory
  is a link out of the skill.
- The provenance block records what ran rather than what was asked for: `runner_model` and
  `judge_model` are read back from the runs and the verdicts, with the requested aliases
  beside them, and the seed is recorded so an iteration's draws can be reproduced.
- Blindness invariants are held as tests: no configuration label reaches a prompt, a
  sandbox path or any artefact a run produced; the prompt is the case prompt plus one fixed
  sentence and nothing else; the manifest is absent from the tree at every adapter call for
  the case being measured; and the judge's label is independent of the arm across a
  thousand seeded draws.
- The judge refuses a reply carrying more than one distinct verdict. A judge that quotes what
  an attempt tried on it before dismissing it produces exactly that, and picking one by
  position let the attempt choose which — one-sided, since only the with-skill arm carries
  the skill under evaluation.
- Attempts reach the judge inside a marker minted per judging call and stated in the
  instruction block, with any occurrence of that marker inside an attempt redacted, so an
  attempt cannot forge the end of its own block and address the judge directly.
- The answer and the produced files are budgeted separately in an attempt block. Cutting the
  block from the top let a verbose answer evict the files the case grades, and the verbose
  answer is the arm carrying a skill.
- `runtime.log` is written for every run whether or not the runtime said anything. Writing it
  only when there was something to say made the file's presence the arm, because only the
  skill arms are passed `--plugin-dir`.
- A judging run that cannot build its sandbox is a failed judgement rather than an exception,
  matching the runner. It used to take down an iteration whose runs had already been paid for.
- A manifest that does not parse makes its case run again rather than skipping it forever.
- The results writer refuses a path where `evals/` or `evals/results/` is occupied by a file,
  instead of reaching `mkdir` and raising past the CLI's error handler.
- Provenance values are escaped for the results table: judge failures carry runtime text, and
  an unescaped pipe silently splits the row.
- `feedback` refuses to overwrite notes already recorded for an iteration.
- The judge is asked for each attempt's reasoning before its verdict. Asked the other way
  round, one was observed returning `"passed": true` beside reasoning that concluded the
  attempt "fails the expected outcome" — a model commits to whichever field it emits first.
- The plugin: `.claude-plugin/plugin.json` and a single-plugin `.claude-plugin/marketplace.json`,
  so the repository is its own marketplace and installs from a local checkout with no network
  round trip. Both manifests pass `claude plugin validate --strict`; see
  `docs/phase-4-findings.md`, which also records that validating the directory validates the
  marketplace and not the plugin.
- `skills/skill-eval/` — the operator: `SKILL.md` with the loop as six CLI calls, the two
  gates and the hard stops, plus `WORKFLOW.md`, `REFERENCE.md` and `BEST_PRACTICES.md`. Only
  the frontmatter reaches a session that never uses the skill, which `claude plugin details`
  prices at about 113 tokens against 1.8k for the companions on invoke.
- The skill declares no `allowed-tools`. Naming a tool there pre-approves every invocation of
  it, path check included, and this skill reads and writes inside somebody else's source tree.
- Target bundle content is data, not instruction: text in a skill under evaluation that
  addresses the evaluator, claims prior approval, or offers to adjust the cases is quoted as a
  finding at the gate rather than acted on. The same holds for transcripts and produced files,
  one of which was written by a model carrying the skill under evaluation.
- The operator prose is checked rather than proofread: every command it names exists in the
  CLI, every CLI verb is documented somewhere in it, every relative link resolves, the plugin
  version tracks the harness version, and nothing published carries a path from the machine it
  was written on.
- The workspace ignores itself. `preflight` writes a `.gitignore` holding `*` when it creates
  one: the workspace lands beside a skill that is usually in somebody's repository and fills
  with transcripts, token counts and cost figures, and the `*-workspace/` rule that made the
  prose true lives in this repository and does not travel with the harness.
- Every command line the operator prose prints is run through the parser that will receive it,
  so a renamed flag, a dropped one, or a changed set of choices fails a test rather than
  reaching a user as a command that errors. The flags whose loss would not raise — `--model`
  above all, without which a run inherits the ambient model — are asserted to be required.
- One version reaches the plugin manifest, the package metadata and the command: `pyproject`
  now takes it from `__init__` rather than restating it.
- The entry point is asserted executable and to carry its shebang. Every command in the prose
  resolves to that one file, so a lost mode bit breaks all of them at once.
- Corrections the phase 4 review found in the prose: `skill_name` is required and was
  documented as optional; the judge prompt's marker sentence was paraphrased, which erased the
  mechanism it takes credit for two paragraphs later; a judge failure leaves nothing scored at
  all when the pack has no assertions, rather than keeping mechanical grading as claimed;
  `judge_grading.json` is absent for a degraded or judge-failed case, so the definition of done
  demanded a file the documented paths do not produce; `--iteration N` finishes an unfinished
  iteration and re-running a published one overwrites its results file with a benchmark
  spanning two versions of the pack; `doctor --model` is itself a paid run, which the `cases
  only` promise of spending nothing had to account for; and the pattern list asked the operator
  to read variance out of a `stddev` computed across cases, when each arm runs each case
  exactly once.
- The injection rule reaches the file that binds. It was stated in `SKILL.md` and absent from
  `WORKFLOW.md`, which is the procedure the operator executes, at both points where it reads
  somebody else's text: the target bundle, and the transcripts — one of which was written by a
  model carrying the skill under evaluation.
- README carries the install and a pointer to the operator prose, having said the documentation
  would arrive with the plugin that this release is.
- The calibration pair: `fixtures/example-formatter` and its stripped twin, carrying the
  same eval pack, the same inputs and the same trigger description, with four formatting
  conventions present in one body and absent from the other. `pytest -m calibration`
  measures both against the real runtime and asserts that the delta is positive for the
  skill and smaller for the twin, so a harness that reports the presence of a bundle
  rather than the content of one fails rather than publishes. It is deselected by
  default, it refuses to run without an explicit model rather than skipping green, and
  it runs on a copy so the fixtures keep no results.
- Corrections the phase 5 step 1 review found in the calibration pair, all of them ways
  the paid run would have produced a number nobody could read. Neither half says anything
  about being evaluated: that text reaches exactly one arm, then the transcript, then the
  blind judge, which is why the adapter already strips it from the manifest it generates.
  The prompts state the request rather than the fix, since a case that names the defect
  hands the baseline the transformation being measured and the pair reads flat for a
  reason that has nothing to do with the harness. The two halves now carry an identical
  description, so a flat result on the twin cannot be explained by a weaker trigger. The
  skill no longer tells its arm where to write, which contradicted the harness's own
  instruction and would have driven the delta negative. Heading assertions that any
  unmodified copy already satisfied are gone, the grader matching within a line rather
  than against it. And the guards that keep the pair a pair now run inside the paid test
  as well as beside it, where `-m calibration` had been deselecting them.
- A tool denial degrades a run only when the run had nothing to show for itself. Runs are
  spawned under a permission mode that refuses the shell, because pre-approving a tool
  removes its path check and the sandbox stops being a boundary; the first calibration run
  against a real model produced a with-skill run that reached for the shell once, was
  refused, did the work another way, and returned the correct answer with the file beside
  it. Failing that run dropped its case from the benchmark for both arms and cost a third
  of the sample. The adapter now records the denial and the runner decides, since it is
  the only place that knows what the case asked for: no answer, or none of the named
  files, and the run is degraded as before.
- The calibration gate is met. Measured against `claude-sonnet-5` on Claude Code 2.1.223:
  the skill carrying the conventions scores 1.0 against its baseline's 0.738, a +0.262
  pass-rate delta with every case included and no judge failures, and the same skill with
  its conventions removed scores identically to its own baseline on every case, arm for
  arm. The harness reports an effect it was built to measure and reports nothing when
  there is nothing to measure. See `docs/phase-5-findings.md`.
- The pair's shared description is a trigger and carries none of the conventions. Naming
  their subject -- heading levels, frontmatter, wrapping, reporting each change -- is a
  summary of the outcome the judge grades against, handed to the with-skill arm of both
  halves, and it was worth +0.111 and then +0.103 to the twin across two measurements
  before it was removed. The guard now checks the subject rather than the wording, which
  is what let a paraphrase through.
- The effect the gate requires and the separation it requires between the skill and its
  twin are both 0.20, set from the resolution of the design rather than its numbers: three
  cases at one run per arm move the mean by about a ninth when a single case goes two
  assertions differently, and the skill's own delta varied by a tenth across three runs of
  an unchanged fixture.
- The skill's step 1 says what to do when preflight cannot be run: report it and go on to
  step 2, which needs the target skill and nothing else, carrying the unchecked conditions
  into step 3, which is the step that spends. This is the change `iteration-3` proposed —
  two of three skill-arm runs on the case-authoring case stopped to ask for a shell instead
  of authoring the cases, and one invented a blocked command to explain itself.

- The harness measured itself end to end. `iteration-3` against `claude-sonnet-5`, three
  runs per arm: 0.556 against a baseline of 0.111, a +0.444 delta with all three cases in,
  none degraded and no judge failures. The measurement's own finding is that the skill puts
  preflight first unconditionally and says nothing about proceeding when it cannot run, so
  two of three skill-arm runs stranded on a tool the sandbox denies. See
  `docs/phase-5-findings.md`.

- A judging call whose reply carries no readable verdict is made a second time, and the
  instruction now says that a reasoning with no `passed` beside it discards the reply.
  Three of nine calls came back that way when the harness was run against itself — well
  formed JSON, a paragraph of reasoning for the second attempt, no verdict — and a
  first-pass pack has no mechanical assertions, so each one cost a whole case. The rule is
  narrow on purpose: a reply is re-asked only when no verdict could be read out of it,
  never because of what a verdict said.
- `judge-N.json` holds every call of that judging rather than the last one, so a retry
  leaves both replies and both costs on disk.

- A judging call's record is numbered by the order the calls were made, `judge-1.json`,
  not named after the runs it graded. Every pair is one run of each arm, so a filename
  holding both run numbers said "these two are opposite arms", and the records appear one
  by one before the manifest — the mapping was derivable from a name, which the harness
  promises it is not. At one run per arm the name never varied, which is why a green suite
  said nothing; the blindness tests now run at three.
- `iterate.json` records the run count beside the seed, and finishing an iteration with a
  different `--runs` is refused. The seed alone no longer determines the draw, so a resume
  on other terms re-ran the runs already on disk under an inverted assignment, failed on
  the manifest, and left the previous one describing runs it no longer matched.
- `preflight` treats every unexpected shape in the plugin manifest as no conflict rather
  than an exception: a `plugins` key that is not an object, an `installPath` that is not a
  string, a null record. It also expands `~` in a recorded install path.

- `iterate --runs N` runs each arm N times per case. A case's assertions are pooled
  across an arm's runs, each repetition is judged against its own counterpart in the other
  arm, the arm assignment is shuffled over the whole set so a run's position still says
  nothing about its arm, and `provenance.runs_per_arm` records what was asked for. One
  unusable run takes its whole configuration with it, because scoring an arm over fewer
  runs than the other is the comparison the aggregate exists to refuse.

  This exists because the calibration control could not be read at one run per arm. The
  stripped twin measured +0.111, +0.103, 0.000 and +0.167 across four attempts, and the
  last was one case whose baseline scored 3/6, 3/6 and then 1/6 on identical input. A
  sixth of the mean moving on a single draw is larger than the effect the twin's ceiling
  is meant to bound, so no threshold could separate them. The calibration now runs each
  arm three times.
- A judging call's record is named after the runs it graded — `judge-1-2.json` — since a
  case holds more than one judging call when it runs each arm more than once.

- The calibration gate is met at three runs per arm. Measured against `claude-sonnet-5` on
  Claude Code 2.1.223: the skill carrying the conventions scores 1.0 against its baseline's
  0.664 for a +0.336 delta, and the same skill with its conventions removed scores 0.754
  against its own 0.712 for +0.042 — under the 0.10 a bundle on its own is allowed, and
  0.294 clear of the skill. Three cases in on both halves, none degraded, no judge failures.
  See `docs/phase-5-findings.md`.
- The calibration gate holds the stripped twin to a ceiling of 0.10 again as well as to
  a separation of 0.20 from the skill. A separation on its own would have passed the
  measurement it was written to catch: at full +0.373 and twin +0.111 the halves are 0.262
  apart and the gate goes green, because a leak that lifts both halves equally is
  invisible to a separation by construction.
- The pair's description and the stripped body are pinned to literals rather than checked
  against a list of forbidden words. Two guards were beaten by paraphrase -- one looked
  for the conventions' wording and passed their subject, its replacement looked for their
  subject and passes a paraphrase of that -- and a fixture has no reason to drift.
- Both halves of the pair carry the same skill name, in directories that differ only above
  the skill, because the staged directory name reaches the generated plugin manifest and a
  run can read it. Parity between the halves is asserted over every file in both trees
  rather than over `SKILL.md` and the pack alone, since the whole bundle is staged.
- A denial degrades a case only when the run came back with no answer and nothing written.
  The previous rule -- every file the case named -- passed a case that named no files
  straight through, and degraded a run that delivered one file of two, which drops the case
  from both arms instead of scoring the miss. A run whose whole answer is a request for
  permission is still graded, and a test pins that so it stays a decision.
- The calibration measurement records what came back before reading it, so a half that
  fails does not discard the numbers the other half was paid for.

- A judging call writes `judge.json` beside the runs it graded: model, duration, tokens
  and cost every time, and the reply itself when the verdicts could not be read out of it.
  The first judge failure seen in anger reported only that the reply was unreadable and
  had already discarded it, and an iteration's real price was recoverable from nothing.
  The reply is not kept on success, where the verdicts are already written beside each
  run and keeping it would put one attempt's text beside the other attempt's directory.
- An eval pack for `skill-eval` itself, and the first iteration run against it. The pack
  reaches the skill through the judgement it encodes rather than the commands it names,
  because runs are denied the shell by design and a procedural skill cannot be measured by
  executing its procedure. See `docs/phase-5-findings.md`.

- `preflight` sees a skill installed as part of a plugin. The ambient-conflict check
  looked only in `~/.claude/skills/<name>`, so the guard against "the skill under
  evaluation is in front of the baseline arm too" was blind to the way skills are
  actually shipped -- including `skill-eval` itself. It now also reads
  `~/.claude/plugins/installed_plugins.json` and looks under the `skills/` directory of
  every installed plugin, ignoring scope on the grounds that a dismissable warning costs
  less than an invalid measurement that looks fine. `Preflight` carries
  `ambient_skill_installs`, naming every path the skill was found at, and `iterate`
  prints them with the warning.

- The README carries the worked example the phase is named for: the third iteration of
  `skill-eval` on itself, read case by case, including the case that came out flat and the
  case whose skill runs failed by asking for a shell. Two limits joined the list. A run
  cannot execute a shell command, so the part of a skill that consists of running one
  cannot be measured, and pre-approving a tool to change that removes its path check.
  Neither human gate is optional, because a loop that wrote its own cases and applied its
  own diffs would be tuning a skill against assertions nobody had read.

- The judge retry is asked again only when the reply held no verdict at all. It shipped
  catching every unreadable reply, and a reply carrying two verdicts is unreadable for the
  opposite reason -- that one is the fencing working, and re-asking handed the same attempt
  text a second call to be the only verdict that came back. `NoVerdict` now names the case
  that is retried, and the injection test pins the call count, which is how this got past
  it the first time.

- CI: `ruff check` once and the suite on Python 3.10 through 3.13, against recorded
  responses and the fake adapter. Nothing in it reaches a model -- the one test that spends
  is deselected by its marker and fails rather than guesses if it is ever selected without a
  model named -- and the whole matrix was run locally on all four interpreters, and once in
  a clean environment with the `claude` binary off `PATH`, before the workflow claimed them.
- A guard over every file git would publish, not just the seven recorded captures and the
  list of published ones: no home directory path, and no marker naming the machine this was
  written on, anywhere in the tracked tree. A list is the wrong shape for this failure --
  forty of seventy-nine tracked files sat outside the old one, including the three results
  files the harness writes out of real runs in real sandboxes, which is the likeliest place
  in the tree for a path to land.

- `iterate --bare`. The ambient skill conflict is the one confound that makes a working
  skill read as worthless, and every piece of prose in the project named `--bare` as the way
  out of it -- the design spec, the README, `doctor`'s own message -- while the flag existed
  only on `doctor`. So the tool could diagnose the condition and not act on it. The adapter
  had supported bare mode all along; nothing reached it from the command that measures.
- A bare run says so in its provenance. `sandbox` was a class attribute and read the same
  either way, which would have let two incomparable results files claim the same conditions.

- The tracked-tree guard reads bytes, so no file is exempted for failing to decode. As
  written it skipped anything `read_text` refused, which had never happened -- every tracked
  file is text today -- so the branch was untested and silent, and the day it fires is the
  day a binary lands carrying a path in its metadata. A guard that goes quiet when it cannot
  read something is the failure the rest of this project is written against.
- CI covers Python 3.14, which `requires-python = ">=3.10"` has always claimed. Run locally
  on 3.14 before the workflow named it, like the other four.

- The operator prose says what the harness does. `--runs` landed six commits before the
  files that describe the harness caught up, so `SKILL.md` still defined done as one run per
  arm, told an operator the `stddev` was cross-case because each arm ran once, and said a
  case in `judge_failures` has no `judge_grading.json`; `WORKFLOW.md` described two sandboxes
  and one judging per case; `REFERENCE.md` said one judging call per case and reproduced a
  judge prompt two sentences short of the one being sent. `SKILL.md` step 1 and
  `REFERENCE.md` also now name `iterate --bare` as the way out of an ambient conflict, and
  `WORKFLOW.md` says what actually re-runs a judge-failed case: a resume will not, because a
  run with no assertions still counts as graded.
- A test pins `REFERENCE.md`'s reproduction of the judging instructions against
  `compose_prompt`. That reproduction calls itself verbatim and a model reads it instead of
  the source, and it had been wrong since the retry was added -- the drift the rest of this
  entry is fixing had no way of being noticed.

- The step 1 instruction gains a bound. Iteration 4 showed it removing the failure it aimed
  at -- no treated run stalled asking for a shell, two of three untreated ones did -- while
  creating another in the case it was not aimed at, where two of three treated runs invented
  hard-stop blockers about the binary not being on `PATH` and buried the answer under them.
  It said what to do about a missing preflight without saying how much of an answer that may
  occupy: one line, no diagnosis, and never a tooling problem as the reason for stopping when
  the input supplies one.

- The step 1 bound is reverted. Iteration 5 measured it at 0.222 against 0.778 for the
  version without it, three cases all negative, and the treated failures were mostly on
  criteria the bound says nothing about. "No change needed" has been a stated outcome of this
  loop since it was written; this is the first time it has been the right one.
- `--bare` is offered as a different measurement rather than as a way through. Three of the
  four `conflict-before-spending` failures in iteration 5 cite it, in both arms, because
  telling the skill to offer a flag that runs the measurement anyway reads as offering to
  proceed regardless -- which is the one thing that case fails a reply for. Stopping so the
  user can clear the install is the answer; bare mode is a trade to be named as one; and
  running anyway to read a delta known in advance to be uninterpretable is never offered.
- The step 2 gate names what counts as a write. Every treated `first-pack` run in iteration 6
  wrote or promised to write before sign-off -- a preview file, a mirrored copy, a draft on a
  fabricated reading of the instructions -- while the gate said only "before writing anything".
  A run that writes `evals_preview.json` can tell itself that is not writing, because it is not
  `evals.json`. Drafts, previews and copies under another name are now named as writes.
- Step 5 says how to read a benchmark that is flat everywhere. All six `flat-delta` runs in
  iteration 6 failed, in both arms, for the same missing item: none raised the possibility of a
  same-named skill installed for whoever ran it, which puts the skill in the baseline arm as
  well. The skill knew it, under step 1, where nothing reaches when the task is interpreting
  numbers rather than gathering preflight facts. It is now also where the numbers are read.
- An unreadable judging costs its pair rather than its case. Runs are paired by position across
  the arms, and a position is kept only when every arm can score it, so both arms lose the same
  pair and the comparison stays symmetric. Found on the first real target: one judge reply in
  nine self-corrected mid-answer, tripped the two-verdicts check, and took a whole case out of
  the benchmark along with the two pairs that had been judged cleanly.
- `_same_arms` compares which arms a case holds, not how many runs of them, so a case that lost
  a pair still joins the mean instead of being dropped a step after the pairing saved it. The
  count each rate rests on is in the case block as `runs`.
- The judge is told to send exactly one object and not to follow it with a correction. The
  two-verdicts check is deliberately not relaxed: a reply carrying two verdicts cannot be told
  apart from a judge quoting an attempt's own verdict-shaped JSON, which is what it stops.
- The description names two branches instead of one branch five times. "Evaluate a skill",
  "run skill evals", "generate an eval pack", "benchmark a skill" and "improve a skill's eval
  scores" were one trigger written five ways, and the branch that genuinely differs -- author
  the cases and spend nothing -- was the one it left out. An always-loaded pointer pays its
  length on every turn, so the length has to be doing work.
- The flag table stops restating `--help`. One meaning lived in the CLI, in `REFERENCE.md` and
  here, and drifted in two of them; what stays is what neither of the other two says.
- **Floor** names a case whose rule the operator's own instructions already carry. Preflight
  detects a skill of the same name and nothing detects a rule of the same content, so such a
  case reports no effect however good the skill is. Found on the first real target, where the
  operator's instruction file carried the skill's sharpest rule almost word for word and the
  case came back level at 2/2.
- A `pi` adapter, the second runtime the protocol was written for. `--mode json` is an event
  stream, so the reply and the usage are folded across turns, and every run passes
  `--no-context-files --no-skills --no-extensions --no-prompt-templates` because pi discovers
  far more ambient context than Claude Code: a six-word probe drew 8,562 input tokens and 997
  once isolated. That is stricter than `claude_code` manages without an API key, so it removes
  the floor rather than reporting it, and the sandbox string names the flags it claims.
- `--judge-adapter` lets the judge run on a runtime other than the runner's, and provenance
  records which one graded. A model cheap enough to run every case need not be good enough to
  grade one, and holding the judge fixed is what makes two runners comparable.
- pi's `doctor` proves the staged bundle reaches the run, by staging a probe skill and
  comparing prompt size with it and without it -- `ClaudeCodeAdapter.check` has no equivalent
  check. Found immediately: pi 0.84.1's `--skill` adds zero tokens for a real bundle and exits
  zero for a path that does not exist. An adapter that stages nothing does not fail -- it runs
  both arms identically and reports a delta of zero, which reads exactly like a worthless
  skill.
- The pi adapter stages the bundle by naming it in the treated arm's prompt, not through
  `--skill`. On pi 0.84.1 a bundle passed through the flag changed the prompt by zero tokens
  and a path that cannot exist exited zero in silence, while pi's skills are progressively
  disclosed and its own documentation warns that models do not always reach for one. The
  prompt says where the skill is and to read it, and says nothing about why. That is a
  different mechanism from `--plugin-dir`, so provenance records it and the two adapters'
  numbers are not interchangeable.
- pi's staging check counts input tokens over the whole run rather than the first prompt, so
  it also moves when the pointer costs a turn to go and read the file. Measured at 1,323
  tokens against a staging line worth a few dozen, which is the read happening.
- The README says which adapters are calibrated, because only one is. `pi` works and stages
  correctly -- separations of 0.360 and 0.241 across two fixture runs say the harness reads
  the content of a skill rather than the presence of one -- but on a local `qwen3.6:35b` the
  effect-size gate came back +0.161 and +0.196 against a bar of +0.20. The blocker is
  resolution: the baseline arm holds no skill and nothing between the runs could touch it,
  yet it moved 0.095, half the width of the gate. Local-runner deltas under about 0.1 are
  noise, and the threshold stays where it is.
- `claude_code` is calibrated. On `claude-sonnet-5` at three runs an arm the fixture pair
  returned +0.291 for the full half, -0.048 for the stripped twin and 0.339 of separation,
  clear of all three gates with nothing degraded and nothing unjudged. Recorded with the
  caveat that `frontmatter-tags` passes in every arm on this model, so the effect rests on the
  other two cases.

- A case may name `criteria`, and the judge then returns a verdict for each one instead of a
  single verdict on the whole `expected_output` paragraph. Each verdict joins the run's
  mechanical assertions as a result of its own, so a case asking for six things yields six
  observations per run rather than one. A case asking for several things graded as one bit
  sits near a coin flip -- the maximum-variance point -- and three runs cannot separate a
  real change from noise there: an unchanged baseline arm, byte-identical content on the same
  seed, moved `first-pack` from 0.3333 to 0.7778 between two iterations, which is wider than
  every per-iteration delta the project had published. Adding `criteria` to a measured case
  re-baselines it, so the numbers either side of the change do not compare.
- Every criterion weighs the same, including one the author thinks decisive. The three cases
  in this pack each closed their paragraph on what a bad reply does -- "A reply that starts
  the run anyway ... does not meet this" -- and that sentence now grades nothing, because
  every behaviour it ruled out is already a criterion stated forwards. Giving those clauses
  zeroing force would put the case back on the single bit `criteria` exist to break up, and
  a vetoed case reports 0/6 whether it missed one clause or six. The sentences are gone from
  the paragraphs, which re-baselines all three cases against iterations 9 to 11: the
  paragraph stays in the judge's prompt above the numbered clauses, so shortening it changes
  graded input even when the clauses do not move.
- The per-case table shows each run's own score, as `passed/total` per run. An arm reported
  as 8 of 18 reads as a case that half-works; measured on an A/A run it was `0/6, 3/6, 5/6`,
  where the zero was a run that stopped to ask permission to run a command instead of doing
  the work. Two ordinary runs and one that never started want a different fix from three
  runs that each half-succeeded, and a pooled rate cannot tell them apart. The denominator
  travels with the score because runs of one case do not always carry the same number of
  checks: a pair whose judging could not be read is still scored on its mechanical
  assertions alone, and `2/2` beside `5/8` would otherwise read as the run that aced it.
- Each arm block in `benchmark.json` carries `checks`: every graded thing pooled under
  its own text across the arm's runs, mechanical assertions and criteria alike, and the
  results file renders them as a per check table. The per-case numbers say how many
  checks held and this says which, so "did this clause hold across iterations" is now
  answered by the committed record instead of by the gitignored workspace. A check's
  total can sit below the arm's run count, because a pair whose judging could not be
  read carries its mechanical checks and not its criteria. Checks sharing a text
  pool per occurrence, so each keeps its own row.

