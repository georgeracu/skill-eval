# skill-eval

[![checks](https://github.com/georgeracu/skill-eval/actions/workflows/checks.yml/badge.svg)](https://github.com/georgeracu/skill-eval/actions/workflows/checks.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

**A with/without-skill benchmark for agent skills that checks it can measure before it
tells you a number.**

Installing a skill changes what an agent does. Sometimes for the better, sometimes not,
and often not at all. skill-eval runs every case in a skill's eval pack twice in
separate working directories, once with the skill and once without it (or against the
previous version of the skill), grades both arms mechanically, has a blind judge grade
what a script cannot, and reports the difference with the run-to-run noise beside it.

Before you trust any of that, a calibration pair shows the harness can see an effect it
is known to contain and stays flat on one it is known not to.

**Documentation:** https://georgeracu.com/skill-eval/

## What a result looks like

`fixtures/calibration/` holds one formatting skill in two versions. One body carries
four formatting conventions; the other carries none. Name, description, eval pack and
input files are identical, so the only thing that can move the number is whether the
conventions reached the model. On Claude Code with `claude-sonnet-5`, three runs an arm:

| Skill under test | Pass-rate delta (with minus without) | Gate |
| --- | --- | --- |
| `with-conventions` | **+0.291** (1.000 against 0.709) | must reach +0.20 |
| `without-conventions`, the stripped twin | **-0.048** | must stay under +0.10 |

The two deltas are 0.339 apart against a required 0.20. If the first row ever comes back
flat, the harness is wrong rather than the skill, and nothing it has measured can be
read.

Every iteration writes an `iteration-N.md` like
[this one from the tool's own eval pack](skills/skill-eval/evals/results/iteration-12.md):
provenance (runtime, models, seed, content hashes), pass rate, time and tokens per arm
with standard deviations, the spread measured on identical content, and every check that
got better or worse, with raw fractions.

## What makes it different

- **It checks the instrument first.** The calibration pair above is the bar every
  runtime adapter has to clear before its numbers are trusted. Claude Code has cleared
  it. The `pi` adapter has not, and the docs say so.
- **It refuses numbers it cannot stand behind.** A case whose with-skill runs never
  loaded the skill is inconclusive and stays out of the delta. A pair whose judging
  failed is left out of both arms. A run that timed out or errored never contributes a
  plausible score.
- **The judge is blind.** It sees two answers labelled A and B in an order drawn
  independently of which arm produced them, and nothing it reads names the arm.
- **It compares versions, not only presence.** `--baseline snapshot` measures the skill
  against the copy you took before your last edit, so you can see whether the edit
  helped.
- **A human signs off twice.** Cases are proposed and approved before anything runs, and
  the improvement diff is proposed and applied by a person. A loop that wrote its own
  cases would be marking its own homework.
- **It tells you when the baseline is contaminated.** `doctor` and `preflight` name every
  place a skill of the same name is installed for your user, which would put it in the
  baseline arm too and read as "no effect". `iterate --bare` runs both arms with no
  user-level context at all.

## Try it

Python 3.10+ and the `claude` CLI are the only requirements; the harness has no runtime
dependencies.

```bash
git clone https://github.com/georgeracu/skill-eval
cd skill-eval
python -m venv .venv && .venv/bin/pip install -e .
.venv/bin/skill-eval doctor
.venv/bin/skill-eval iterate --skill fixtures/calibration/with-conventions/example-formatter \
  --model claude-sonnet-5 --runs 1
```

`doctor` checks the runtime before anything is spent. The iteration is a cheap first
taste: three cases, one run per arm, so six runs and three judging calls, all real model
calls on whatever account Claude Code is signed into. Results land in
`fixtures/calibration/with-conventions/example-formatter/evals/results/iteration-1.md`.
One run per arm is noisy; use `--runs 3` before you trust a delta.

To drive it conversationally instead, install it as a Claude Code plugin and ask for a
skill to be evaluated. It is listed in the `georgeracu` marketplace, which lives in the
[sdd-skills](https://github.com/georgeracu/sdd-skills) repository; skill-eval does not
depend on sdd-skills.

```
claude plugin marketplace add georgeracu/sdd-skills
claude plugin install skill-eval@georgeracu
```

The [getting started guide](https://georgeracu.com/skill-eval/getting-started/) covers
both routes, and [writing an eval pack](https://georgeracu.com/skill-eval/eval-pack/)
covers your own skills.

## How it compares

Pick the tool by what you need to know.

- **`claude plugin eval`** (Claude Code v2.1.269 and later) is the native option for
  Claude Code plugins. It runs each case with and without the plugin, three runs by
  default, in runs isolated from your personal configuration, and has a `--threshold`
  that exits non-zero and a `--max-cost-usd` ceiling. If you want a CI gate on a Claude
  Code plugin today, start there.
  ([docs](https://code.claude.com/docs/en/plugin-evals))
- **Anthropic's skill-creator plugin** runs a similar with/without comparison while you
  iterate on one skill inside a Claude Code conversation.
- **skill-eval** is for when you need to know the measurement itself is sound: a
  calibration that must pass on your runtime and model, a blind pairwise judge, the
  spread on identical content next to every delta, comparison against the previous
  version of the skill, two human gates, and an adapter layer that is not tied to one
  agent runtime.

`claude plugin eval` and skill-creator do not read each other's case files, and
skill-eval's `evals.json` has its own schema
([reference](https://georgeracu.com/skill-eval/reference/)), so moving between them means
porting cases.

## Runtimes

| Runtime | Status |
| --- | --- |
| Claude Code (`claude_code`) | Calibrated on `claude-sonnet-5` |
| pi (`pi`) | Experimental. Runs and stages correctly, but has not passed the calibration; on local models read a delta under about 0.1 as noise |
| Codex, Gemini CLI, Copilot CLI | Not yet. An adapter is the extension point, and it is done when it passes the calibration pair |

Numbers are not comparable across runtimes, models or runtime versions. Every results
file records all three.

## What it does not do yet

- **No CI gate.** `iterate` exits 0 when it publishes, whatever the delta. A threshold
  exit code is planned.
- **Runs inherit your user-level configuration** (skills, settings, hooks) unless you
  pass `--bare`, which needs an API key because it never reads OAuth or the keychain.
- **Runs get no shell** unless the eval pack grants specific commands through
  `runner_settings`, so the part of a skill that consists of running something is not
  measured by default.
- **It is not cheap at scale.** On skill-eval's own pack, a measured run averaged about
  220,000 tokens, and an iteration is cases × runs × two arms of them. Small tasks spend
  far less.

[Reading the numbers](https://georgeracu.com/skill-eval/reading-the-numbers/) is the
part of the docs worth reading before you quote a result: what the tokens column
measures, what the sandbox bounds and what it does not, and how the calibration works.

## Documentation

- [Getting started](https://georgeracu.com/skill-eval/getting-started/)
- [Writing an eval pack](https://georgeracu.com/skill-eval/eval-pack/)
- [Reading the numbers](https://georgeracu.com/skill-eval/reading-the-numbers/)
- [The loop and the gates](https://georgeracu.com/skill-eval/the-loop/),
  [workflow](https://georgeracu.com/skill-eval/workflow/),
  [reference](https://georgeracu.com/skill-eval/reference/) and
  [best practices](https://georgeracu.com/skill-eval/best-practices/)
- The same material in this repository: [`GUIDE.md`](GUIDE.md) and
  [`skills/skill-eval/`](skills/skill-eval/)

## Contributing

Runtime adapters are the most useful contribution: each one is self-contained, and the
calibration pair defines when it is finished. [`CONTRIBUTING.md`](CONTRIBUTING.md) says
what a pull request needs, including the two invariants (blindness and failing closed)
that are not up for negotiation, and [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md) says how
to behave here.

## Maintainer

[George Racu](https://github.com/georgeracu) maintains skill-eval.

## Licence

MIT. See [`LICENSE`](LICENSE).
