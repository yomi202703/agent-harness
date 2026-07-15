# Incremental ingestion

Never rescan all transcripts for a daily review.

1. Keep one cursor per absolute source path with byte offset and file size.
2. Read complete JSONL records after the offset.
3. Select user-authored text and compact metadata; ignore tool-result user records.
4. Redact common secret shapes and cap stored excerpts.
5. Append to a device-specific pending shard for the event date.
6. Atomically advance the cursor only after the shard write succeeds.
7. Build a daily review from that day's shards.
8. Read raw source lines only when a cited item needs verification.

Hierarchical reduction is `raw delta -> pending event -> daily review -> weekly review -> capsule STATUS`. A weekly review never reads raw transcripts.

Lifecycle hooks may enqueue source paths or run the scanner. They must not call an LLM, block stopping, or emit conversation content to stdout.

The first scan defaults to the file end so installing the skill never backfills all history. Use `--start-at beginning` only for a newly completed session transcript or an explicitly requested historical import.

See [hooks.md](hooks.md) for the non-blocking Claude Code adapter and the Claude Desktop boundary.
