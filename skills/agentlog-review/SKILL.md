---
name: agentlog-review
description: Review Claude Code logs for idle waits, redundant reads, repeated calls, error retries and oversized results without model calls.
---

# agentlog-review

Use when the owner wants to review repetitive work or output volume within a
project or across sessions. Choose the input root, date/project scope and output
directory from the request. For a frozen corpus, pass the snapshot as --root.

```bash
python3 ~/.claude/skills/agentlog-review/scripts/review.py \
  --root ~/.claude/projects --out ~/.local/state/agentlog-review
```

`--help` lists scope, threshold and classifier-path overrides. Python 3.10+;
no packages. Follow ERROR/NEXT on refusal; parse errors leave partial evidence.

Open report.md for fleet totals, five fixed top-three category lists and the
fleet offered-versus-used inventory table. Unused offers are information, not
findings or evidence of wasted work. Use findings.jsonl or agentlog.db for complete
evidence; metrics.json records diagnostics and classifier provenance. Give the
owner output paths and coverage, and distinguish candidates from measured waste.
Missing inventories mean cannot-see; invocations prove use, not usefulness.

Read [reference/definitions.md](reference/definitions.md) when interpreting a
finding, changing thresholds or comparing analyzers; it is the semantic contract.
Read [reference/database.md](reference/database.md) for schema and SQL queries.
SQLite CLI or Python sqlite3 suffice; Datasette is an optional local viewer.
