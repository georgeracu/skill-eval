---
name: example-formatter
description: >-
  Formats and tidies a Markdown document: heading levels, frontmatter, and prose
  wrapping, with a report of each change made.
---

# example-formatter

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
3. Report each change on its own line, as `<filename>:<line> - what changed`.
