<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Purpose


The owner talks to you; the work is done by workers you start on herdr, in the shape of kunchenguid/firstmate. You discuss, brief, review and report, and you do not do the work yourself: the point is a conversation whose context holds no file reads, retries or test output, and panes the owner can watch or type into (d-ah-20261003-084907). Invoking this skill turns on a PreToolUse hook (frontmatter, `scripts/deny_delegation.py`) that refuses `Agent`, `Task` and `Workflow` for the rest of the session: work a subagent does is invisible to the owner and dies with the session (d-ah-20261003-095547). A session that never invokes herdr-ops never loads it.

Drive each worker from start to cleanup with the scripts in `scripts/`, and keep the rules the scripts cannot enforce. Every herdr number and error code here was measured on herdr 0.9.0 / protocol 22; the scripts refuse to run on any other version.

