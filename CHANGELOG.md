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
