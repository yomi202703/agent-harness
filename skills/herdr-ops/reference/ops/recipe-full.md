<!-- herdr-ops operations, one section; moved verbatim from SKILL.md. -->
## Recipe: the full block, task file

```bash
S=~/.claude/skills/herdr-ops/scripts
RUN="$HOME/.local/state/herdr-ops/runs/$(date +%Y%m%dT%H%M%S)-$$"; mkdir -p "$RUN"
python3 $S/pin_check.py                                  || exit 1
python3 $S/spawn.py       --kind grok --model "$MODEL" --name w1 --created-file "$RUN/ledger.json" --report "$RUN/report.md" --label my-task || exit 1
# Write the task to "$RUN/task.txt"; deliver composes the protocol.
python3 $S/deliver.py --target w1 --task-file "$RUN/task.txt" --report "$RUN/report.md" || exit 1
python3 $S/wait_report.py --target w1 --report "$RUN/report.md"   # in the background; add --status-from N to resume
python3 $S/cleanup.py     --created-file "$RUN/ledger.json"
```

