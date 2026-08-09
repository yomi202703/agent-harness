#!/bin/sh
# The cron payload: compute first, word second, deliver third.
#
# The three steps have three different exit codes on purpose. "Nothing to say"
# and "could not say it" must never be the same outcome, because the whole
# point of this agent is that a deadline does not pass unnoticed, and a job
# that fails silently every morning looks exactly like a quiet week.
#
#   0  delivered, or nothing was due
#   2  the store could not be read
#   3  there was something to say and saying it failed
set -eu

ROOT="${TASK_LIST_ROOT:-$HOME/task-list}"
AGENT="${TASK_AGENT_ID:-task}"
OFFSETS="${TASK_OFFSETS:-3,1,0}"
OUTDIR="${TASK_NUDGE_DIR:-$HOME/.openclaw/workspace/task-agent/nudge}"

# The delivery mechanism is a seam, not a decision baked into this script.
# Discord is the intended channel; its OpenClaw plugin is built for 2026.7.1
# and does not load against this 2026.7.2-beta.5 core, so `notify` is the
# interim path. When a matching plugin ships, this flips to `discord` and
# nothing above the seam changes.
DELIVER="${TASK_DELIVER:-notify}"

HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT

# 1. What is due. Deterministic, no model. Exit 2 here means the store could
#    not be parsed, which is not the same as a store with nothing in it.
if ! python3 "$HERE/due.py" --root "$ROOT" --offsets "$OFFSETS" > "$WORK/due.tsv"; then
  echo "nudge: due.py could not read the store" >&2
  exit 2
fi

# 2. Nothing due. Send nothing at all -- not an all-clear, not an empty
#    message. Silence is the designed output on a quiet day, and it is the
#    only thing allowed to be silent.
if [ ! -s "$WORK/due.tsv" ]; then
  exit 0
fi

# 3. Word it. The model gets a closed list and may only phrase it.
{
  echo "Below is the exact list of items that are due, computed already."
  echo "Write a short morning nudge in Japanese naming every item and how many"
  echo "days are left (negative means overdue, say so plainly). Order them as"
  echo "given. Do not add items, do not invent dates, do not offer to do the"
  echo "work. Reply with the nudge text only."
  echo
  echo "due_date<TAB>days_left<TAB>title<TAB>source"
  cat "$WORK/due.tsv"
} > "$WORK/prompt.txt"

if ! openclaw agent --agent "$AGENT" --json --message-file "$WORK/prompt.txt" \
     > "$WORK/agent.json" 2>"$WORK/agent.err"; then
  echo "nudge: agent turn failed" >&2
  cat "$WORK/agent.err" >&2
  exit 3
fi

# The reply text is at result.meta.finalAssistantVisibleText and success is the
# top-level status field. Both were read off a live run rather than guessed --
# an earlier draft assumed a `delivered` key that does not exist, and a wrong
# key here would make every morning look successful.
if ! python3 - "$WORK/agent.json" "$WORK/nudge.txt" <<'PY'
import json, sys
with open(sys.argv[1]) as handle:
    result = json.load(handle)
if result.get("status") != "ok":
    sys.exit(f"nudge: agent status was {result.get('status')!r}")
text = (result.get("result", {}).get("meta", {})
        .get("finalAssistantVisibleText") or "").strip()
if not text:
    sys.exit("nudge: agent produced no text for a non-empty due list")
with open(sys.argv[2], "w") as handle:
    handle.write(text + "\n")
PY
then
  exit 3
fi

# 4. Deliver.
mkdir -p "$OUTDIR"

deliver_notify() {
  # The full text goes to a file that survives; the notification is only the
  # knock on the door. macOS truncates a long notification body, so a nudge
  # that lived only in the banner would lose items silently.
  cp "$WORK/nudge.txt" "$OUTDIR/latest.md"
  count=$(wc -l < "$WORK/due.tsv" | tr -d ' ')
  python3 - "$count" "$OUTDIR/latest.md" <<'PY'
import subprocess, sys
count, path = sys.argv[1], sys.argv[2]
body = f"{count} item(s) due. Full text: {path}"
esc = body.replace("\\", "\\\\").replace('"', '\\"')
subprocess.run(
    ["osascript", "-e",
     f'display notification "{esc}" with title "Task nudge"'],
    check=True,
)
PY
}

deliver_discord() {
  # Restored path. --deliver sends the agent's reply to the channel; no
  # best-effort flag is passed anywhere, so a delivery failure fails the job.
  openclaw agent --agent "$AGENT" --json --deliver --channel discord \
    --session-key "agent:$AGENT:nudge" --message-file "$WORK/prompt.txt" \
    > "$WORK/deliver.json"
}

case "$DELIVER" in
  notify)  deliver_notify || { echo "nudge: notify delivery failed" >&2; exit 3; } ;;
  discord) deliver_discord || { echo "nudge: discord delivery failed" >&2; exit 3; } ;;
  *)       echo "nudge: unknown delivery mechanism '$DELIVER'" >&2; exit 3 ;;
esac

exit 0
