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

Open `report.md`: fleet counts, signal-ranked top sessions, capped category
examples, separate text/PDF/media output rankings, and offered versus used
skills/MCP servers across the selected fleet. `--report-limit` chooses top-N
(default 10); `--report-output-bytes` chooses the output ranking floor (32 KiB).
The lower detection floor remains `--output-bytes=8000`. The summary has a
512 KiB ceiling; its omission notice points to complete evidence.

`agentlog.db` is rebuilt each run and retains tool inputs, context/parent
identity, result sizes, requested reads, configuration usage and findings.
`findings.jsonl` retains every candidate and physical source locator;
`metrics.json` records coverage, diagnostics, thresholds and inventory visibility.
Give the owner output paths and coverage; distinguish candidates from waste.

Query the database with sqlite3 (or Python's standard-library sqlite3).
[reference/database.md](reference/database.md) describes its schema and views.
Datasette is an optional local viewer, never a dependency.

```bash
sqlite3 ~/.local/state/agentlog-review/agentlog.db \
  'SELECT kind,name,offered_sessions FROM fleet_configuration WHERE never_used=1;'
sqlite3 ~/.local/state/agentlog-review/agentlog.db \
  'SELECT * FROM rereads_by_file ORDER BY rereads DESC LIMIT 10;'
```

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
