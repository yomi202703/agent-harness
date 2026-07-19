#!/bin/sh
# veins cheap heartbeat (Phase 5). Pure scripts, no LLM tokens.
# Refreshes candidates from roster channels' new uploads and snapshots the digest.
# The expensive audition + ingest (opus) is NOT run here -- run the `veins` skill
# interactively to process the pending queue.
cd "$HOME/.claude/skills/veins" || exit 1
LOG="$HOME/.claude/veins-lib/cron.log"
echo "=== veins heartbeat $(date) ===" >> "$LOG"

# cron runs a non-interactive shell, which does NOT read ~/.zshrc, so an API
# key exported there is invisible here. Source the key file if present; the
# metadata screen is skipped rather than failing when it is absent.
[ -f "$HOME/.claude/veins-lib/.env" ] && . "$HOME/.claude/veins-lib/.env"
if [ -z "$YOUTUBE_API_KEY" ] && [ -f "$HOME/.zshrc" ]; then
  YOUTUBE_API_KEY=$(sed -n 's/^[[:space:]]*export[[:space:]]*YOUTUBE_API_KEY=["'"'"']\{0,1\}\([^"'"'"']*\).*/\1/p' "$HOME/.zshrc" | tail -1)
  export YOUTUBE_API_KEY
fi
# Primary lane: domain queries from the wiki's thickest concept pages, windowed
# to the week -- the early-warning surface. Measured higher precision than the
# related-graph crawl (78% windowed vs 18-20%).
python3 search.py --from-concepts 25 --window week >> "$LOG" 2>&1
# Secondary lane: re-sample confirmed-good hubs. hop stays at the default 1.
python3 veins.py --from-roster --per-channel 2 --repeat 3 >> "$LOG" 2>&1
# Metadata screen: pull descriptions + spoken language for the pending queue so
# the next interactive session can do the cheap gate-1 cut without re-fetching.
# The keep/drop judgement itself is an agent's job and stays out of cron.
if [ -n "$YOUTUBE_API_KEY" ]; then
  python3 screen.py --status candidate --out "$HOME/.claude/veins-lib/screen" >> "$LOG" 2>&1
else
  echo "YOUTUBE_API_KEY not found -- metadata screen skipped" >> "$LOG"
fi
python3 fetch_channel_meta.py --status roster >> "$LOG" 2>&1   # refresh latest_video_id so the follow-loop stays current
python3 sync_ingests.py >> "$LOG" 2>&1                         # keep ingests table current for the follow-loop diff
python3 digest.py > "$HOME/.claude/veins-lib/latest-digest.md" 2>> "$LOG"
echo "candidates refreshed; metadata + ingests synced; digest -> veins-lib/latest-digest.md" >> "$LOG"
