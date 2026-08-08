---
name: commit-message
description: >-
  Writes a commit message for staged changes, matching the conventions of the
  repository's own history. Use when asked to "write a commit message", "commit
  this", or "describe these changes".
---
# commit-message

## Purpose

Turn a diff into a commit message that reads like the ones already in the log.

## Conventions

1. The subject line is imperative, under 72 characters, and carries no trailing
   full stop: "Add the retry budget", not "Added the retry budget.".
2. The subject says what changed. The body says why it changed, and is omitted
   when the subject already answers that.
3. A change that only moves or renames says so in the subject, so a reviewer
   knows not to read it for behaviour.
4. Issue references go on their own trailer line at the end, never in the
   subject.

## Workflow

1. Read the staged diff and the last twenty subject lines in the log.
2. Where the log disagrees with the conventions above, follow the log: the
   repository's habits win.
3. Draft the message and show it before committing anything.
