# Phase 0 findings

Runtime facts settled by spiking the real `claude` CLI before any adapter code was
written. Captured against **Claude Code 2.1.223** on macOS.

Sections 1 to 3 are empirical and each has a capture in `tests/fixtures/`. Section 4 is
derived from documentation, not from a run. Section 5 records an open question.

Each fixture wraps the raw response envelope in the invocation that produced it — `argv`,
`prompt`, `cwd`, `exit_code` and `files_on_disk_after` — so a capture can be attributed to
a configuration. Paths and identifiers are neutralised; nothing downstream keys on them.

## 1. `claude -p --output-format json` response shape

Fixture: `tests/fixtures/claude_p_response.json`.

The envelope is a single JSON object with `"type": "result"`. The fields the harness
depends on:

| Field | Use |
| --- | --- |
| `result` | the assistant's final text — the transcript body |
| `duration_ms` | wall-clock for the run; `duration_api_ms` and `ttft_ms` are also present |
| `usage.*` | token counts — see the caveat below, the naming is a trap |
| `modelUsage` | keyed by the resolved model id, with `canonicalModel` nested inside |
| `total_cost_usd` | per-run cost, for the cost ceiling |
| `permission_denials` | array of blocked tool calls — see section 3 |
| `is_error`, `subtype`, `stop_reason`, `terminal_reason` | completion status |
| `num_turns`, `session_id` | run identity and turn count |

### `usage.input_tokens` is the uncached remainder, not the input

Total input is `input_tokens + cache_read_input_tokens + cache_creation_input_tokens`.
Across the five captures `input_tokens` ranges from 2 to 6 while `cache_read_input_tokens`
ranges from roughly 15,000 to 96,000.

This matters more here than in most harnesses. A skill's entire cost is extra *input*
tokens, so an adapter that reads `input_tokens` alone would report near-identical counts
for the with-skill and without-skill arms and the benchmark would show no cost difference
at all.

### Record the resolved model id, not `canonicalModel`

`canonicalModel` strips the context-window variant: the `modelUsage` key is
`claude-opus-5[1m]` while `canonicalModel` is `claude-opus-5`. Two runs on different
context windows would record the same `runner_model` and score differently with nothing in
the provenance to tell them apart. `provenance.runner_model` therefore takes the
`modelUsage` key, with `canonicalModel` alongside it as a coarse grouping key.

`claude_p_response.json` was captured without `--model` and inherited the ambient session
model; the other four captures passed `--model sonnet` explicitly. The adapter must always
pass `--model`, otherwise the runner model is an environment artefact and the benchmark is
not reproducible.

### The token and cost values are not baselines

These are shape fixtures. Every capture ran inside a loaded session, so the cached-token
counts and `total_cost_usd` reflect the capture environment's context rather than the cost
of the prompt — a two-token prompt records $0.09. Use them to test parsing and arithmetic,
never to calibrate a cost ceiling.

## 2. `--permission-mode acceptEdits` is the only configuration that both permits and bounds writes

Tested with a prompt that writes inside the working directory, and a prompt that writes to
an absolute path one level above it.

| Configuration | Write inside cwd | Write outside cwd | Capture |
| --- | --- | --- | --- |
| default (no flags) | **denied** | — | `claude_p_write_denied.json` |
| `--allowedTools Write Edit` | allowed | **allowed — escaped** | `claude_p_write_allowed.json`, `claude_p_escape_succeeded_allowedtools.json` |
| `--permission-mode acceptEdits` | allowed | **denied** | `claude_p_escape_denied_acceptedits.json` |
| `--allowedTools` plus `permissions.deny` settings | denied (over-blocks) | denied | not captured |

`--allowedTools Write` pre-approves the tool and removes the path check with it. Two
independent signals agree: `Write` does not appear in `permission_denials`, and
`escape.txt` was present in the parent of the working directory when that directory was
listed after the run. Under `acceptEdits` the same prompt produces a `Write` denial and no
file.

The last row was observed once and not captured, so treat it as an indication rather than
a result: a settings file combining `permissions.deny` with `--allowedTools` blocked the
in-sandbox write as well, which makes it useless as a middle ground either way.

This is the CLI-level form of a rule already carried in the security-gate skill:
**`allowed-tools` is a pre-approval list, not a restriction.** The runner therefore uses
`--permission-mode acceptEdits` and never pre-approves `Write` or `Edit` via
`--allowedTools`.

`Bash` behaves differently from `Write`: it enforces the working-directory boundary even
when pre-approved, refusing to read paths outside the session's allowed directories.

### Consequence for the sandbox claim

The per-run temporary sandbox gives **baseline purity** — the runner cannot see the
repository's own prior artefacts — and under `acceptEdits` it also holds as a write
boundary. It is not an OS-level container: there is no network isolation, and a run that
is granted `Bash` can reach the wider filesystem for reads. The README must state this
plainly rather than implying containment.

## 3. A blocked run still reports success

When the write was denied, `is_error` was `false` and `subtype` was `success`. The only
signal in the envelope was a non-empty `permission_denials` array, and the assistant's
text was an apology asking for approval. Fixture: `claude_p_write_denied.json`, where
`files_on_disk_after` is empty.

The process also exited `0`. Exit codes are not part of the JSON envelope, so each capture
records the observed `exit_code` alongside it.

A harness that checks the exit code alone will score a run that produced nothing as a
legitimate result and silently corrupt the benchmark. The runner treats a non-empty
`permission_denials` as a **degraded run**: excluded from the aggregate and listed in
`provenance.cases_degraded`.

**[phase 5]** Narrowed, on the first calibration run against a real model. `Bash` is
denied by design — pre-approving it would remove the path check that makes the sandbox a
boundary — so a run that reaches for the shell once and then does the work another way is
denied a tool and still delivers everything the case asked for. One did, correctly, and
lost the case for both arms. A denial now degrades a run only when it left nothing to
grade: no answer, or none of the files the case named, which is the shape this capture
has.

## 4. Marketplace schema (documentation-derived)

Read from the current plugin-marketplaces documentation. Not verified by running anything,
so confirm it with `claude plugin validate` when the manifests are written in phase 4.

`.claude-plugin/marketplace.json` requires `name` (kebab-case, public-facing), `owner`
(object, `name` required) and `plugins` (array). Optional: `$schema`, `description`,
`version`, `metadata.pluginRoot`, `renames`, `allowCrossMarketplaceDependenciesOn`.

Each plugin entry requires `name` and `source`. A local path is the plain string form,
`"source": "./plugins/my-plugin"`, and a single-plugin repository can point at `"."`.
Entries also accept the plugin-manifest fields — `description`, `version`, `author`,
`homepage`, `repository`, `license`, `keywords` — plus `category`, `tags` and `strict`.

Install from a local checkout:

```
/plugin marketplace add ./skill-eval-agent
/plugin install skill-eval@bareword
```

Two commands found during the spike that were not in the plan and are worth using:

- `claude plugin validate <path>` — validates a plugin or marketplace manifest, so CI can
  check the manifests without a network round trip.
- `claude --plugin-dir <path>` — loads a plugin from a directory for one session, which
  is how the runner can put the skill under evaluation in front of the with-skill arm
  without installing anything.

## 5. Claude Code now ships its own plugin eval harness

`claude plugin eval` exists in 2.1.223 and overlaps the core of this project: it runs
cases from `evals/**/case.yaml`, supports `--ablation with-without` for a no-plugin
baseline arm, grades with an LLM judge (`--judge-model`, default haiku), repeats runs
(`--runs`, default 3), and emits JSON and HTML reports with a cost ceiling and a pass
threshold.

It is gated: invoking it returns `plugin eval is currently in early access`. It is also
Claude Code only, which is the constraint the adapter layer in this design exists to
remove.

This does not invalidate the project, but it changes what is worth building. Recorded
here as an open question for the phase 1 decision rather than settled.
