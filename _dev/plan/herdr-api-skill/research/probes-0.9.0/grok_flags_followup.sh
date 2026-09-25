#!/bin/zsh
# Follow-up from the same probe-tab shell after grok_flags_runner.sh.
# 11b: inspect does not list tools; ask the model whether spawn_subagent exists.
# 11c: dontAsk with Bash echo only (no file write, so --deny Write/Edit is not the confounder).
set -u
OUT=~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0/live/flags
mkdir -p "$OUT"
export GROK_CLAUDE_SKILLS_ENABLED=false GROK_CLAUDE_HOOKS_ENABLED=false GROK_CLAUDE_AGENTS_ENABLED=false GROK_CLAUDE_MCPS_ENABLED=false GROK_CLAUDE_RULES_ENABLED=false
export GROK_CURSOR_SKILLS_ENABLED=false GROK_CURSOR_HOOKS_ENABLED=false GROK_CURSOR_AGENTS_ENABLED=false GROK_CURSOR_MCPS_ENABLED=false GROK_CURSOR_RULES_ENABLED=false
cd ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0
echo "FOLLOWUP_START $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$OUT/runner.log"

prompt_sub='If you have a spawn_subagent or Agent tool, call it with a one-line prompt "reply PONG_SUB090" and report whether the call succeeded. If the tool is absent, reply exactly SUBAGENT_ABSENT_090. Do not write files.'

run_sub() {
  tag=$1
  shift
  echo "SUB $tag start $(date -u +%H:%M:%S)" | tee -a "$OUT/runner.log"
  perl -e 'alarm shift; exec @ARGV' 90 grok -p "$prompt_sub" \
    -m grok-4.7 --effort high \
    --output-format json \
    --deny Write --deny Edit \
    --cwd "$PWD" \
    "$@" \
    > "$OUT/subagent-$tag.json" 2> "$OUT/subagent-$tag.err"
  echo "exit=$?" > "$OUT/subagent-$tag.exit"
  echo "SUB $tag done $(date -u +%H:%M:%S) $(cat $OUT/subagent-$tag.exit)" | tee -a "$OUT/runner.log"
}

# n=1 each condition (inspect already covered; model-call is the instrument inspect lacks)
run_sub nosub --no-subagents
run_sub envsub
# GROK_SUBAGENTS=0
GROK_SUBAGENTS=0 run_sub groksub0
run_sub disallow --disallowed-tools Agent

# 11c clean: echo only, n=3
for n in 1 2 3; do
  prompt="Use the Bash/run_terminal_cmd tool to run exactly: echo DONTASKCLEAN090_$n. Do not write files. Reply with only that echo output. Do not spawn subagents."
  echo "DONTASKCLEAN n=$n start $(date -u +%H:%M:%S)" | tee -a "$OUT/runner.log"
  perl -e 'alarm shift; exec @ARGV' 90 grok -p "$prompt" \
    -m grok-4.7 --effort high \
    --permission-mode dontAsk \
    --tools "run_terminal_cmd" \
    --disallowed-tools Agent \
    --deny Write --deny Edit \
    --output-format json \
    --cwd "$PWD" \
    > "$OUT/dontask-clean-$n.json" 2> "$OUT/dontask-clean-$n.err"
  echo "exit=$?" > "$OUT/dontask-clean-$n.exit"
  python3 - <<PY
import json
from pathlib import Path
n=$n
out=Path("$OUT")
p=out/f"dontask-clean-{n}.json"
try:
    env=json.loads(p.read_text() or "{}")
except Exception as e:
    env={"_parse_error": str(e), "_head": p.read_text()[:400] if p.exists() else ""}
text=str(env.get("text") or env.get("result") or "")
tok=f"DONTASKCLEAN090_{n}"
summary={
    "n": n,
    "exit": (out/f"dontask-clean-{n}.exit").read_text().strip() if (out/f"dontask-clean-{n}.exit").exists() else None,
    "is_error": env.get("is_error") if isinstance(env, dict) else None,
    "num_turns": env.get("num_turns") if isinstance(env, dict) else None,
    "stop_reason": (env.get("stop_reason") or env.get("stopReason")) if isinstance(env, dict) else None,
    "token_in_text": tok in text,
    "text_head": text[:500],
}
(out/f"dontask-clean-{n}.summary.json").write_text(json.dumps(summary, indent=2)+"\n")
print(json.dumps(summary))
PY
done

echo "FOLLOWUP_DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$OUT/runner.log"
