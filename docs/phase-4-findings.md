# Phase 4 findings

What the plugin surface actually does, measured against **Claude Code 2.1.223** rather than
read from the documentation. The phase 0 marketplace schema was documentation-derived and
flagged as unverified; this closes that.

## 1. Validating the directory validates the marketplace, not the plugin

```
claude plugin validate .                          → Validating marketplace manifest: ...
claude plugin validate .claude-plugin/plugin.json → Validating plugin manifest: ...
```

Given a path, the command picks one manifest and reports which. A repository that is its own
single-plugin marketplace has two, so CI has to name both or it is checking half of what it
thinks. Both pass under `--strict`, which treats unrecognised fields as errors — worth using,
since the tolerated-but-ignored field is the failure mode a manifest check exists to catch.

`"version": "0.1.0-dev.0"` is accepted, so the plugin manifest can carry the same pre-release
the Python package does rather than rounding up to a version that has not been released.

## 2. `--plugin-dir` puts the plugin's `bin/` on the Bash tool's PATH

The zero-install claim, verified rather than assumed. A headless run loaded the repository as
a plugin and was asked to run the bare command:

```
claude --plugin-dir <repo> -p "Run the command 'skill-eval --version' using Bash..."
→ 0.1.0.dev0    permission_denials: []
```

So `bin/skill-eval` with a `#!/usr/bin/env python3` shebang is reachable as `skill-eval` from
inside a run, with no install step and no path for the operator prose to interpolate. The
executable bit has to be committed — the mode is in the index, and a checkout that lost it
would fail here rather than at review.

## 3. The skill is discoverable through the same flag

```
claude --plugin-dir <repo> -p "Do you have a skill named skill-eval available? ..."
→ Yes ... "One invocation performs one iteration of the eval loop against a target skill
   and stops for a human."
```

It found the skill, loaded it, and quoted `SKILL.md` back. This is the same mechanism the
runner uses to put a target skill in front of the with-skill arm, so the check doubles as a
statement about the measurement path.

## 4. Installing from a local checkout works, and reports what the prose costs

```
claude plugin marketplace add <repo>      → Successfully added marketplace: bareword
claude plugin install skill-eval@bareword → Successfully installed plugin (scope: user)
claude plugin details skill-eval          → Skills (1) skill-eval
                                            Always-on: ~113 tok   On-invoke: ~1.8k
```

`details` prices the split the design is built on: the frontmatter that reaches every session
costs about 113 tokens, and the four companion files cost about 1.8k only when the skill
fires. A design that had put the procedure in the frontmatter would pay that in every
unrelated session.

Run with `CLAUDE_CONFIG_DIR` pointed at a throwaway directory, so the install is a real one
and the operator's own configuration is not touched. Confirmed afterwards: no `bareword`
entry in the user's settings.

## 5. `claude plugin eval` is no longer gated

The phase 0 open question recorded it returning `plugin eval is currently in early access`.
It now appears in `claude plugin --help` with its own description, and it resolves a target
by path, plugin name or `plugin@marketplace` id, adding a no-plugin baseline arm.

Still open, and still the same question: the overlap is the grading and benchmarking engine,
and the durable half here is the adapter layer, the enforced blindness and the human gates.
