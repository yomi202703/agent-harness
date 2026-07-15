# Incremental ingestion

Never rescan all transcripts for a daily review.

1. Keep one cursor per absolute source path with byte offset and file size.
2. Read complete JSONL records after the offset.
3. Select user-authored text and compact metadata; ignore tool-result user records.
4. Redact common secret shapes and cap stored excerpts.
5. Append to a device-specific pending shard for the event date.
6. Atomically advance the cursor only after the shard write succeeds.
7. At 03:00, build daily reviews from bounded pending shards through yesterday.
8. Read raw source lines only when a cited item needs verification.

`daily_review.py` sends only the bounded validated `STATE.json` projection and at most 240 new ingress events to the model. Shard text is untrusted input. The structured result must cite only supplied `source_ref` values and retain every prior supported item with its original citation. After validation, it replaces `SUMMARY.md`, `HARVEST.md`, `HANDOFF.md`, `STATE.json`, and `COMPLETION.json`, then routes accepted records under `00-inbox/routed/reviewed/<date>/`. Routed source paths remain valid audit references.

`COMPLETION.json` records the input fingerprint, schema and prompt versions, routed sources, cumulative category counts, delta count, delta fingerprints, and completion time. No pending input succeeds without creating an empty review. A late delta is compiled against the validated state. A missing model CLI, malformed output, invented reference, or write/routing failure exits nonzero and keeps pending ingress and the last valid projection. Scheduled execution does not initialize the personal-ops home or rebuild indexes.

Busy days make bounded progress: one run consumes at most 240 complete records from a day, leaves the remaining shard suffix pending, and continues to later eligible days. A failed day is reported nonzero but does not stop later days from being attempted.

Publication uses a day-scoped `.publish-journal.json`. Each operation records the exact byte size and SHA-256 of its original, selected, and remaining states, so recovery never infers state from ambiguous prefix equality. Reviewed destinations are content-addressed, created without overwrite, and verified when already present. On an ordinary exception, pending bytes and the prior review are restored. After an abrupt process death, the next run calls journal recovery before model work: it first restores a stranded canonical review backup, then either finalizes a published remainder or reconstructs an unpublished original from the reviewed copy. It removes only destinations created by the interrupted transaction and cleans the recorded stage. Recovery never removes a destination named by the prior manifest.

An exact delta fingerprint already listed by the current completion manifest is a replay, not new evidence. The reviewer verifies the existing routed audit source, consumes the recreated pending bytes through the same journal protocol, and returns a no-op without calling the model or changing projection state, counts, sources, fingerprints, or completion time.

Hierarchical reduction is `raw delta -> pending event -> daily review -> weekly review -> capsule STATUS`. A weekly review never reads raw transcripts.

Lifecycle hooks may enqueue source paths or run the scanner. They must not call an LLM, block stopping, or emit conversation content to stdout.

The first scan defaults to the file end so installing the skill never backfills all history. Use `--start-at beginning` only for a newly completed session transcript or an explicitly requested historical import.

See [hooks.md](hooks.md) for the non-blocking Claude Code adapter and the Claude Desktop boundary.
