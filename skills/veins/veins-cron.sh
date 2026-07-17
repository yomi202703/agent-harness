#!/bin/sh
# veins cheap heartbeat (Phase 5). Pure scripts, no LLM tokens.
# Refreshes candidates from roster channels' new uploads and snapshots the digest.
# The expensive audition + ingest (opus) is NOT run here -- run the `veins` skill
# interactively to process the pending queue.
cd "$HOME/.claude/skills/veins" || exit 1
LOG="$HOME/.claude/veins-lib/cron.log"
echo "=== veins heartbeat $(date) ===" >> "$LOG"
python3 veins.py --from-roster --per-channel 2 >> "$LOG" 2>&1
python3 fetch_channel_meta.py --status roster >> "$LOG" 2>&1   # refresh latest_video_id so the follow-loop stays current
python3 sync_ingests.py >> "$LOG" 2>&1                         # keep ingests table current for the follow-loop diff
python3 digest.py > "$HOME/.claude/veins-lib/latest-digest.md" 2>> "$LOG"
echo "candidates refreshed; metadata + ingests synced; digest -> veins-lib/latest-digest.md" >> "$LOG"
