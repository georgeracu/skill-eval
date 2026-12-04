# Contributing

## Dev setup

Python 3.10+.

```bash
python -m venv .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
.venv/bin/ruff check .
```

`ruff format` is not used here; only `ruff check` runs, in CI and locally.

## The documentation site

`site/` builds the site with Astro Starlight. Run `npm ci` and then `npm run dev` in
`site/` to preview it. The pages other than the home page and the 404 page are
generated from `GUIDE.md`, the CHANGELOG and `skills/skill-eval/*.md`, so edit those
files and not the generated pages. The README is the landing page and feeds no page;
keep it short and put anything longer in `GUIDE.md`.

## The calibration suite is the bar

`fixtures/calibration/` holds a skill and its stripped twin, and pointed at the first
the harness should report a clearly positive delta and at the second nothing. That is
the check that the instrument itself works, and it is the bar an adapter has to clear
before it is trusted:

```bash
SKILL_EVAL_CALIBRATION_MODEL=<model> .venv/bin/python -m pytest -m calibration -s
```

It spends real model calls, which is why `-m calibration` is deselected by default
(`addopts` in `pyproject.toml`) and is never run as part of the ordinary suite. A new
adapter that has not been pointed at the fixture pair and come back clean ships marked
experimental in its own module docstring, the README and `--help`, not silently as
one adapter among equals.

## What makes a good PR here

Two invariants are load-bearing and the tests that pin them are not to be weakened,
loosened, or worked around with a different assertion that happens to pass:

- **Blindness.** Nothing may reveal which run held which arm until every verdict is
  written — not a path, not a prompt, not a name in an intermediate artefact.
- **Failing closed.** A run that did not happen — timed out, errored, stopped short —
  must never contribute a plausible number to a published statistic. Dropped silently
  or counted silently are both wrong; it goes in `cases_incomplete` instead.

If a change touches `iterate.py`, `benchmark.py`, `judge.py`, or an adapter, and a test
in `test_blindness.py` or the fail-closed assertions in `test_benchmark.py` would need
to change to make it pass, that is a signal to stop and re-read the invariant rather
than a signal to update the test.

## No local paths

Nothing committed may carry an absolute path from the machine it was written on —
a home directory or a cloud-sync folder path. `tests/test_scaffold.py` checks every
tracked file for it; run the full suite before opening a PR, not just the tests you
touched.
