# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- A documentation site at https://georgeracu.com/skill-eval/. It is generated from the
  guide, the CHANGELOG and the operator files in `skills/skill-eval/`, so the pages
  change only when their sources do (#78).

- A `pi` run records `tool_calls` in `timing.json`: the tool name and the `path`,
  `pattern` and `glob` arguments of every tool call, read from the session pi saves under
  `HOME`. Each run is now pinned with `--session-id` in place of `--no-session`. Like
  `skill_activated`, the field is written after the case's manifest, and the judge input
  does not change (#69).

### Changed

- The README is a short landing page: what skill-eval measures, a result, how to try
  it, how it compares with `claude plugin eval`, and its current limits. The long
  sections it held (install, a first iteration, cost, the eval pack, the tool on
  itself, the limits and the calibration) moved unchanged to `GUIDE.md`, which the
  documentation site now reads in place of the README. The generated pages are the
  same apart from their edit links.

- The repository moved from the `bareword` organisation to `georgeracu/skill-eval`. The
  plugin manifest, the package URLs, the README and `SECURITY.md` name the new owner, and
  `LICENSE` names George Racu as the copyright holder. GitHub redirects the old address.

- The plugin installs from the `georgeracu` marketplace that `georgeracu/sdd-skills`
  hosts: `claude plugin marketplace add georgeracu/sdd-skills`, then
  `claude plugin install skill-eval@georgeracu`. A checkout loads it with
  `claude --plugin-dir`.

- The calibration case `table-left-alone` names the stripped twin's workflow in its
  prompt: read the file, save it under the same name and say what changed. Every arm now
  gets those steps, so the twin's body carries no instruction its baseline lacks. On pi
  1.5.2 with a local model the twin still cleared its ceiling in only one run of three;
  the findings note has the numbers (#68).

- The `pi` adapter passes `--thinking minimal` on every run, so a run no longer inherits
  the operator's `defaultThinkingLevel`, and the `sandbox` provenance string names the
  level. On Ollama the level is on or off rather than graded, which the README and the
  pi 1.5.2 findings note record; the earlier note that pi drops the level was wrong (#67).

- The `pi` adapter passes `--tools +grep,+find,+ls`, so a run can list and search a
  directory while `bash` stays denied. On pi 1.5.2, a run without them could open a
  file only at a path it already knew. The `sandbox` provenance string names the flag,
  so numbers measured before and after the change do not compare.

### Fixed

- The README's first-iteration section names `evals/results/` inside the skill as the
  place of `iteration-N.md`, and says that a single run can leave a case inconclusive
  (#76).

## [0.4.0] - 2026-11-16

### Added

- When runs fail, judging fails or the call aborts after the iteration started, `iterate`
  prints the `skill-eval iterate ... --iteration N` command that finishes it on stderr,
  and `iteration-N.md` carries it under the provenance table. Paths stay as typed (#43).
- A judging call that fails with `exit N`, `timed out after ...` or `runtime error: ...`
  is retried twice with a jittered backoff. Three pairs in a row, across cases, that still
  fail with the same such reason abort the iteration with exit 2 and the resume command,
  and nothing is published (#42).
- Every run records `skill_activated` in `timing.json`: whether its Claude Code session
  loaded the staged skill, or `null` when no session could be read. The value is written
  after the case's manifest. A case whose with-skill runs all read false is inconclusive
  and leaves `run_summary` and the delta through `cases_incomplete`, and is named in the new
  `cases_inconclusive`. `iteration-N.md` shows activation per arm per case (#44).

### Changed

- **Breaking:** a pair whose judging failed is left out of the score in both arms, instead
  of being scored on its mechanical assertions alone. A case with no fully judged pair
  moves to `cases_incomplete`, out of `run_summary` and the delta, and the delta caption
  names how many pairs were left out. `benchmark.json` gains `pairs_unjudged`. An
  iteration in which every judging call failed published a delta of -0.25 that no
  criterion supported (#41).

### Fixed

- `__version__` and the plugin manifest say 0.3.0. Releases 0.2.0 and 0.3.0 shipped
  with 0.1.0, so `--version` and every result's `harness_version` named the wrong
  release. A test now ties a release version to the newest CHANGELOG release.
- The README no longer says no second adapter exists, and WORKFLOW.md says that
  `--iteration N` can re-judge a published iteration, which is what it does (#49).

## [0.3.0] - 2026-11-08

### Added

- An optional top-level `runner_settings` field in `evals.json` names a Claude Code
  settings file inside the pack, passed to every measured run through `--settings`
  and never to the judge, so a case can run an allowlisted command such as
  `python3 -m unittest` or `git`. `validate` checks that the file is inside the pack,
  exists and holds a JSON object. Adapters that cannot pass it on refuse it, and
  `iterate` refuses before any run is spent. Provenance records the path and a
  content hash, `sandbox` gains `+ runner settings`, and a resume after the file
  changed counts as input drift. Enable Claude Code's sandbox in the same file,
  because allowlisted commands run code the agent wrote.

## [0.2.0] - 2026-11-06

### Added

- `--pack <dir>` on `preflight`, `validate`, `iterate`, `snapshot` and `feedback`
  reads an eval pack kept outside the skill, so installers that copy the skill no
  longer copy the pack. Input files are then relative to the pack and must be under
  `files/`, results go to `<pack>/results/`, the workspace sits beside the pack, and
  a pack inside the skill under another name is refused. Without `--pack` nothing
  changes (#36).

### Fixed

- The next iteration number also counts the committed `iteration-N.md` results, so
  a fresh clone or a moved pack, whose workspace starts empty, no longer numbers
  the next run 1 and overwrites the committed results.
- The Claude Code judge call now passes the verdict shape as a JSON Schema, so a
  reply with unbalanced braces or the wrong number of criteria can no longer
  reach the parser. Adapters without structured output keep the prompt-stated
  shape (#34).

## [0.1.0] - 2026-09-02

### Added

- Deterministic core: `evalpack`, `preflight`, `workspace`, `grade`,
  `benchmark` and `report`, with no model in the loop and no runtime
  dependencies. Staging strips the pack's own `evals/` from the skill copy so
  the with-skill arm can't read the answer key; grading never credits a
  prohibition it couldn't check or a run marked failed; aggregation reports
  `n` beside every statistic and leaves incomplete cases out under
  `cases_incomplete` rather than scoring them as zero. `preflight`,
  `validate`, `snapshot` and `feedback` round out the CLI alongside `iterate`
  and `doctor`.

- Runner and adapters: `runner.execute` stages a sandbox, runs a case in an
  environment allowlisted rather than inherited (no ambient tokens or cloud
  credentials reach it), and always leaves `transcript.md`, `outputs/` and
  `timing.json` behind, recording a timeout, a non-zero exit or a denied tool
  as a failed run rather than raising. Two runtimes ship: `claude_code`,
  calibrated at a 0.339 separation with its stripped-twin baseline inside a
  0.10 ceiling, and `pi`, which stages correctly but is not itself calibrated
  — its local-model deltas read as noise below about 0.1. A `fake` adapter
  runs the loop and its tests with no tokens spent.

- Blind judge: two attempts are shown as A and B in an order drawn
  independently of which arm produced them, tested over whole iterations
  rather than trusted from the generators alone. Attempts are fenced inside a
  per-call marker, redacted wherever it appears inside an attempt's own text,
  so an attempt can't forge the end of its block and address the judge
  directly — the same fencing treats target-skill text that addresses the
  evaluator as a finding, not an instruction. A case may declare `criteria`
  for a verdict per criterion instead of one verdict on the whole answer. An
  unreadable reply is asked again exactly once; two verdicts in one reply is
  the fencing working, not a retry.

- Iterate loop: `skill-eval iterate` runs every case in both arms, grades,
  judges and publishes in one call. The comparison arm is "no skill" or, via
  `--baseline snapshot` against a copy from `skill-eval snapshot`, an earlier
  version of the skill. `--runs N` runs each arm N times per case, pools
  assertions across an arm's runs, and shuffles arm assignment across the
  whole set. A seed is minted once per iteration and persisted, so a resumed
  call reproduces the arms already on disk; a completed case is skipped, a
  degraded one (a failed run, unjudged and left out of the aggregate) is
  retried. `--bare` runs the measurement itself in the isolated case.

- Reporting: `benchmark.json` carries per-arm stats with `n`, `checks` (every
  assertion and criterion pooled under its own text), and a provenance block
  recording the model and runtime that actually ran and judged the case, plus
  the seed. Results render as `iteration-N.md` inside the skill's own
  `evals/results/` — the harness's only write path into the target skill,
  enforced by resolving the path — with a per-run `passed/total` table and a
  per-check table for which clause held.

- Claude Code plugin: `.claude-plugin/plugin.json` and a single-plugin
  `.claude-plugin/marketplace.json` let the repository install as its own
  marketplace with no network round trip. `skills/skill-eval/` ships the
  operator prose (`SKILL.md`, `WORKFLOW.md`, `REFERENCE.md`,
  `BEST_PRACTICES.md`) describing the loop as six CLI calls plus two human
  gates that are never optional. Every command and flag it names is checked
  against the CLI's own parser; the skill declares no `allowed-tools`, since
  pre-approving one would remove the path check that keeps it safe to work
  inside somebody else's source tree.

- `doctor` reports the runtime binary, version, authentication state and,
  given a model, whether the fields the harness reads are still present in a
  response, without reporting who the runtime is logged in as. It reports
  whether `skill-eval` resolves by name on `PATH`, and names every place a
  same-named skill is installed for the user, ambient or via a plugin — the
  condition where the baseline arm carries the skill too. `doctor --bare`
  checks the isolated case, which needs an API key.

- Failing closed runs through the design: a run that can't be verified is
  scored as failed, an incomplete case is left out of the aggregate, and an
  unreadable judge verdict costs a judgement rather than the run it graded.
  Blindness — the arm label never reaching a prompt, a sandbox path, a judge,
  or the tree while a case is being measured — is enforced procedurally and
  pinned by tests over thousands of seeded draws; it holds for what the
  harness sends and writes, not as a guarantee against an operator who
  chooses to go and look.
