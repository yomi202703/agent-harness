<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Recipe: the full block, brief inline

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py                                  || exit 1
python3 $S/spawn.py       --kind grok --model "$MODEL" --name w1 --created-file "$RUN/ledger.json" --report "$RUN/report.md" --label my-task || exit 1
printf '%s\n' "Write your report to $RUN/report.md by writing $RUN/report.md.tmp in the same directory then renaming it; that file is your only completion signal; do not run \`herdr server stop\`, \`herdr update\`, any herdr leaf with no arguments, or \`herdr machine\`, or \`herdr --machine\`; close nothing you did not create. If you need a decision from me, append one line \`needs-decision: <question>\` to $RUN/report.md.status and end your turn; if you cannot continue, append \`blocked: <why>\` there; I answer in this pane. <task>" > "$RUN/brief.txt"
python3 $S/deliver.py     --target w1 --text-file "$RUN/brief.txt"           || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md"   # in the background; add --status-from N to resume
python3 $S/cleanup.py     --created-file "$RUN/ledger.json"
```

