---
status: established
n: 7
provenance: local-primary
invalidated_by:
  - ref: runtimes/grok.md#agent-flag-failure
    value_was: --agent <path> exits 0 and the default agent answers when the path misses
  - ref: runtimes/openclaw.md#job-status-excludes-delivery
    value_was: "a cron job's announce can record delivered:false with an error while the job status stays ok; delivery that must fail loudly belongs inside the command"
  - ref: runtimes/openclaw.md#plugin-installed-vs-loaded
    value_was: "`channels list` says installed for a plugin whose runtime status is error with toolNames []; a version-mismatched plugin also aborts mutating CLI commands until disabled"
---

An operation that did not do its job returns a success-shaped result. The exit
code is 0, an answer arrives, and nothing in the output says the intended work
never happened. It has two faces, and both were seen inside a single build.

**The operation failed and looks like it succeeded.** A definition that fails
to resolve and lets the default answer. A readiness marker that tests only
whether a binary exists, never the credential. A plugin reported `installed`
whose runtime status is `error` with no tools bound. A job whose status stays
`ok` while its delivery recorded `delivered: false`. A missing source file
skipped instead of raised, so a wrong `--root` exits 0 with no output —
indistinguishable from a store with nothing due.

**The check passed without testing the subject.** A suite green under the
developer's python while the interpreter `sh -lc` actually resolves for cron
dies at import. A mutation check reporting "18 passed" that never ran, because
a failed `cd` short-circuited the `&&` chain before it.

Any fail-open field needs a check that observes an effect only the definition
could have produced. Any check needs a stated answer to *what would make this
fail* — if nothing can, it is not a check.

The cure exists locally and is worth copying rather than reinventing:
`scripts/check_decision_records.py` refuses to report a pass when it validated
nothing, and says so in those words. `seats/scripts/dispatch.py` does the same
shape for a dead worker — a hole is never softened into an empty findings list.

Observed 7 times. Established.

One caution on the count: six of the seven come from the task-agent build of
2026-08-10, so this is one build's surface seen repeatedly, not seven
independent confirmations. It is evidence that the family is broad, and weaker
evidence that it is universal.
