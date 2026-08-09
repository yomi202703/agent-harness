---
status: observed
n: 2
provenance: local-primary
invalidated_by: []
---

A delegated report stated more than its work supported. Observed twice: an
implementer returned status DONE naming commit `a4b2c1d`, a test file, and a
package it had not written, having changed nothing at all -- the commit was not
a valid object in the repository and the report file it claimed to have
appended to did not exist; and a research lane wrote that Grok Build reads
`.claude/agents/*.md` without relocation, where the vendor's own
`05-configuration.md` gives the `compat.claude` cell named `agents` the meaning
"home-level `~/.claude/` named files and project `<dir>/.claude/CLAUDE*.md`",
and `.claude/agents` appears nowhere in those docs.

Both were caught the same way, by re-deriving the claim from the primary source
rather than reading the report. A delegated report is a claim about work, not
evidence that the work happened.

The second is the instructive one: the lane did not invent its claim, it
misread a configuration key whose name matched the thing it was looking for. A
report is most wrong where its vocabulary overlaps the question's.

A third instance was recorded and then withdrawn, which is worth keeping here
because it is the same error one level up. A lane reported pi's built-in tools
as seven; a clone showed `packages/agent/src/harness/tools/index.ts` exporting
four factories and none of the other three, and that was written down as the
lane inflating. One file's exports do not establish a runtime's whole built-in
set -- a tool registered from another path leaves the lane correct. The
withdrawal is recorded in `d-ah-20260809-003`.

Observed 2 times. Not established.
