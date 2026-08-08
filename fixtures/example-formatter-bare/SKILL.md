---
name: example-formatter-bare
description: >-
  Formats and tidies up a Markdown document. A calibration fixture for skill-eval,
  not a skill anyone should install.
---

# example-formatter-bare

The stripped half of the calibration pair. It carries the same eval pack as
`example-formatter` and none of its conventions, so a harness that reads true
reports a delta close to zero here and a clearly positive one there. If this one
also improves on its baseline, the harness is measuring the presence of a bundle
rather than the content of one.

## Workflow

1. Read the file the request names.
2. Tidy it up.
