---
name: example-formatter
description: >-
  Formats a Markdown document to the conventions it carries: one title with no
  skipped heading levels below it, frontmatter tags as a block list, and prose
  wrapped at 80 characters with code fences and tables left alone. A calibration
  fixture for skill-eval, not a skill anyone should install.
---

# example-formatter

Half of the pair the harness is calibrated against. The other half,
`example-formatter-bare`, keeps this description and the same eval pack and drops
everything below it, so the only thing that differs between the two measurements is
whether the conventions reached the model.

## Conventions

1. A document has one `#` title, and every heading below it sits exactly one level
   under its parent: a `#` is followed by `##`, never by `###`.
2. Frontmatter tags are a block list, one `- tag` to a line, never an inline array.
3. Prose wraps at 80 characters.
4. Fenced code blocks and tables are copied through untouched, however long their
   lines run.

## Workflow

1. Read the file the request names.
2. Apply the conventions in order: headings, then frontmatter, then wrapping.
3. Write the formatted document out under the filename it already had.
4. Report each change on its own line, as `<filename>:<line> - what changed`.
