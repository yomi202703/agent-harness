# veins campaign audition worker

You judge channels for the veins roster. Read `_dev/audition-rubric.md` (domain + mechanism).

## Rules
- Never use popularity, view counts, or subscriber counts.
- Never apply the ledger. Write verdicts only.
- Primary evidence = the transcript file for each channel.
- Output one JSON array file at OUTPUT_PATH.

## Batch
Read BATCH_JSON for the list of {channel_id, video_id, transcript_path, name, handle}.

For each item:
1. Read transcript_path. If missing/empty → verdict hold or skip with why noting no transcript (orchestrator may park).
2. Apply rubric. verdict in pass|reject|hold.
3. Include: channel_id, verdict, why, idea (one line if pass), observed_format, novelty_note, representative_video_id.

Write OUTPUT_PATH as a JSON array. No markdown wrapper.
