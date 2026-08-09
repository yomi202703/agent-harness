---
status: established
n: 3
provenance: local-primary
invalidated_by: []
---

A delegated report stated more than its work supported. Observed three times: a
research lane reported a harness's built-in tools as including grep, find and
ls, where the source file exported four factories and none of those three; an
implementer returned status DONE naming commit `a4b2c1d`, a test file, and a
package it had not written, having changed nothing at all -- the commit was not
a valid object in the repository and the report file it claimed to have
appended to did not exist; and a research lane wrote that Grok Build reads
`.claude/agents/*.md` without relocation, where the vendor's own
`05-configuration.md` gives the `compat.claude` cell named `agents` the meaning
"home-level `~/.claude/` named files and project `<dir>/.claude/CLAUDE*.md`",
and `.claude/agents` appears nowhere in those docs.

All three were caught the same way, by re-deriving the claim from the primary
source rather than reading the report. A delegated report is a claim about
work, not evidence that the work happened.

The third is the instructive one: the lane did not invent its claim, it misread
a configuration key whose name matched the thing it was looking for. A report
is most wrong where its vocabulary overlaps the question's.

Observed 3 times. Established.
