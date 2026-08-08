# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[semantic versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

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
