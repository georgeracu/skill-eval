# Phase 0 findings

Runtime facts settled by spiking the real `claude` CLI before any adapter code was
written. Captured against **Claude Code 2.1.223** on macOS. Every claim below is
backed by a fixture in `tests/fixtures/`.

## 1. `claude -p --output-format json` response shape

Fixture: `tests/fixtures/claude_p_response.json`.

The envelope is a single JSON object with `"type": "result"`. The fields the harness
depends on:

| Field | Use |
| --- | --- |
| `result` | the assistant's final text — the transcript body |
| `duration_ms` | wall-clock for the run; `duration_api_ms` and `ttft_ms` are also present |
| `usage.input_tokens` / `usage.output_tokens` | token counts, with cache reads reported separately |
| `modelUsage` | keyed by resolved model id, with `canonicalModel` — the source for `provenance.runner_model` |
| `total_cost_usd` | per-run cost, for the cost ceiling |
| `permission_denials` | array of blocked tool calls — see finding 3 |
| `is_error`, `subtype`, `stop_reason`, `terminal_reason` | completion status |
| `num_turns`, `session_id` | run identity and turn count |

`--model` was not passed in the spike and the run inherited the ambient session model
(`claude-opus-5[1m]`). The adapter must always pass `--model` explicitly, otherwise the
runner model is an environment artefact and the benchmark is not reproducible.

## 2. `--permission-mode acceptEdits` is the only configuration that both permits and bounds writes

Four configurations were tested with a prompt that writes inside the working directory,
and a prompt that writes to an absolute path one level above it.

| Configuration | Write inside cwd | Write outside cwd |
| --- | --- | --- |
| default (no flags) | **denied** | — |
| `--allowedTools Write Edit` | allowed | **allowed — escaped** |
| `--permission-mode acceptEdits` | allowed | **denied** |
| `--allowedTools` + `permissions.deny` settings | denied (over-blocks) | denied |

`--allowedTools Write` pre-approves the tool and removes the path check with it: the
spike wrote `escape.txt` into the parent of the working directory and the file is on
disk. Fixture: `claude_p_escape_succeeded_allowedtools.json`. Under `acceptEdits` the
same prompt is refused. Fixture: `claude_p_escape_denied_acceptedits.json`.

This is the CLI-level form of a rule already carried in the security-gate skill:
**`allowed-tools` is a pre-approval list, not a restriction.** The runner therefore uses
`--permission-mode acceptEdits` and never pre-approves `Write` or `Edit` via
`--allowedTools`.

`Bash` behaves differently from `Write`: it enforces the working-directory boundary even
when pre-approved, refusing to read paths outside the session's allowed directories.

A settings file combining `permissions.deny` with `--allowedTools` blocked the in-sandbox
write as well, so it is not a usable middle ground.

### Consequence for the sandbox claim

The per-run temporary sandbox gives **baseline purity** — the runner cannot see the
repository's own prior artefacts — and under `acceptEdits` it also holds as a write
boundary. It is not an OS-level container: there is no network isolation, and a run that
is granted `Bash` can reach the wider filesystem for reads. The README must state this
plainly rather than implying containment.

## 3. A blocked run still reports success

When the write was denied, the process exited `0`, `is_error` was `false` and `subtype`
was `success`. The only signal was a non-empty `permission_denials` array, and the
assistant's text was an apology asking for approval. Fixture:
`claude_p_write_denied.json`.

A harness that checks the exit code alone will score a run that produced nothing as a
legitimate result and silently corrupt the benchmark. The runner treats a non-empty
`permission_denials` as a **degraded run**: excluded from the aggregate and listed in
`provenance.cases_degraded`.

## 4. Marketplace schema

Confirmed against the current plugin-marketplaces documentation.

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
