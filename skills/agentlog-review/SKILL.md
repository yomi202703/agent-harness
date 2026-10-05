---
name: agentlog-review
description: Review Claude Code session logs for redundant reads, repeated calls, error retries, oversized results and unused offered skills or MCP servers; produce session and fleet reports without model calls.
---

# agentlog-review

Use when the owner wants to see where Claude Code work repeats or produces large
outputs, within one project or across sessions. Choose the input root, date/project
scope, and output directory from the owner's request. Python 3.10+; no packages.

```bash
python3 ~/.claude/skills/agentlog-review/scripts/review.py \
  --root ~/.claude/projects --out ~/.local/state/agentlog-review
```

For frozen-corpus review, pass that snapshot as `--root`. `--since YYYY-MM-DD`
selects complete sessions active since that UTC date; `--project NAME` selects an
exact encoded project directory or logged cwd basename. `--help` lists policy
threshold overrides. Outputs must be outside Git repositories and the input root.
A refusal prints ERROR and NEXT; follow NEXT. Parse errors leave a partial report
and return a nonzero status.

Open `report.md`: fleet category counts, top sessions/files, biggest outputs,
unused offered configuration, then each session's findings. `findings.jsonl`
retains every candidate and physical source locator; `metrics.json` records
coverage, parse diagnostics, thresholds, usage and configuration visibility.
The report limits examples, not detection. Give the owner the report path and
coverage, and distinguish candidates from measured waste.

Missing configuration inventories mean **cannot-see**, never found-none.
Invocations establish use, not usefulness. The logs cannot establish semantic
equivalence across tools, output consumption, shortest verified paths, marginal
waste, shell/external mutations or precise branch residency. Read ranges are
requested bounds and may exceed returned content. A child or inline sidechain
mutation does not invalidate parent Read residency: a legitimate parent reload
after that mutation can be flagged as a reread (known false positive).
Codex logs are deferred.
Read [reference/definitions.md](reference/definitions.md) when interpreting a
finding, changing thresholds, or comparing to another analyzer.
