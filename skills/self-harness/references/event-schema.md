# Event schema

Normalized local turns use `self-harness-turn/v1`: `id`, `surface`, `session_id`, `turn_index`, `timestamp`, `cwd`, bounded secret-redacted `user_text` and `assistant_text`, deduplicated `tools` and `skills`, `outcome`, and source references.

Derived synchronized events use `self-harness-event/v1`: `event` (`opportunity`, `invoked`, `fulfilled`, `missed_trigger`, or `correction`), `skill`, `route`, `turn_id`, `surface`, `date`, `confidence`, `rule`, `evidence_hash`, and a short redacted `cue`.

Raw transcripts and tool outputs never enter `~/personal-ops`. Each machine contributes an independent `YYYY-MM-DD.<device>.jsonl` shard. Adapters may read changing vendor formats permissively, but must emit this stable schema. Unsupported records are ignored, not guessed. Cursor state is local and keyed by absolute source path.
