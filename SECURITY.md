# Security

## What a run can and cannot reach

**Environment is allowlisted, not inherited.** A spawned run gets `PATH`, `HOME`,
`LANG`, `LC_ALL`, `LC_CTYPE`, `TMPDIR`, `TZ` and whatever an adapter explicitly adds
(`BASE_ENV` in `src/skill_eval/adapters/__init__.py`). A GitHub token, a cloud
credential, anything else sitting in the caller's shell — none of it reaches a run
unless an adapter names it.

**The skill under evaluation never gets a tool pre-approved by name.** Under the
`claude_code` adapter, `--allowedTools` is never used, because naming a tool there
removes its path check — measured once as a `Write` leaving its working directory.
Permission is granted only through `acceptEdits`, which approves file edits inside
the sandbox and nothing else.

**Judge blindness is enforced by fencing.** An attempt's text is fenced as untrusted
data behind a token minted per judging call (`judge.fence_token`), so a
prompt-injection attempt embedded in an attempt cannot pass itself off as an
instruction to the judge — it is data between fence markers the model was told to
grade, not follow.

**The `pi` adapter has no permission model.** Its own docs say built-in tools read,
write and run shell commands with the permissions of the invoking process; there is
no equivalent of `acceptEdits`. The adapter denies the shell outright
(`--exclude-tools bash`), but nothing bounds what its `write` and `edit` tools can
reach beyond the working directory a run was given — that is a limitation, not a
mitigation, and it is stated here plainly rather than left to be discovered.

**`claude_code`'s sandbox bounds writes, not reads and not the network.** Each run
gets a fresh working directory it cannot write above, but it can always reach the
internet, and it could read the wider filesystem were a shell ever opened to it. Eval
cases must not touch live external state; that is a rule about how cases are written,
not a property the sandbox gives you for free.

## Reporting a vulnerability

Use GitHub security advisories on `georgeracu/skill-eval` for private disclosure. This
is a personal open-source project with no SLA — it will be looked at, but not on a
promised timeline.
