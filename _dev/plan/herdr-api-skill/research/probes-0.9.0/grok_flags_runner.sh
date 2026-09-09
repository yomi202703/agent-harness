#!/bin/zsh
# Run from a probe-tab shell, NOT an agent pane. n=3 tiny grok -p flag checks.
set -u
OUT=~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0/live/flags
mkdir -p "$OUT"
export GROK_CLAUDE_SKILLS_ENABLED=false GROK_CLAUDE_HOOKS_ENABLED=false GROK_CLAUDE_AGENTS_ENABLED=false GROK_CLAUDE_MCPS_ENABLED=false GROK_CLAUDE_RULES_ENABLED=false
export GROK_CURSOR_SKILLS_ENABLED=false GROK_CURSOR_HOOKS_ENABLED=false GROK_CURSOR_AGENTS_ENABLED=false GROK_CURSOR_MCPS_ENABLED=false GROK_CURSOR_RULES_ENABLED=false
cd ~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0
echo "FLAGS_START $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee "$OUT/runner.log"
echo "grok $(grok --version)" | tee -a "$OUT/runner.log"
echo "pwd $PWD HERDR_PANE_ID=${HERDR_PANE_ID:-} HERDR_TAB_ID=${HERDR_TAB_ID:-}" | tee -a "$OUT/runner.log"
env | grep '^HERDR_' | sort > "$OUT/herdr-env.txt"

SCHEMA='{"type":"object","properties":{"token":{"type":"string"},"tool_called":{"type":"boolean"}},"required":["token","tool_called"]}'

# 11b inspect first (no model call)
{
  echo '=== inspect bare ==='
  grok inspect 2>&1 | tee "$OUT/inspect-bare.txt" | wc -l
  echo '=== inspect --no-subagents (flag after inspect?) ==='
  grok inspect --no-subagents >"$OUT/inspect-no-subagents-after.txt" 2>"$OUT/inspect-no-subagents-after.err"
  echo "exit=$?" > "$OUT/inspect-no-subagents-after.exit"
  echo '=== grok --no-subagents inspect ==='
  grok --no-subagents inspect >"$OUT/inspect-no-subagents-before.txt" 2>"$OUT/inspect-no-subagents-before.err"
  echo "exit=$?" > "$OUT/inspect-no-subagents-before.exit"
  echo '=== GROK_SUBAGENTS=0 grok inspect ==='
  GROK_SUBAGENTS=0 grok inspect >"$OUT/inspect-GROK_SUBAGENTS-0.txt" 2>"$OUT/inspect-GROK_SUBAGENTS-0.err"
  echo "exit=$?" > "$OUT/inspect-GROK_SUBAGENTS-0.exit"
  echo '=== grok --disallowed-tools Agent inspect ==='
  grok --disallowed-tools Agent inspect >"$OUT/inspect-disallowed-Agent.txt" 2>"$OUT/inspect-disallowed-Agent.err"
  echo "exit=$?" > "$OUT/inspect-disallowed-Agent.exit"
  echo '=== grok inspect --disallowed-tools Agent ==='
  grok inspect --disallowed-tools Agent >"$OUT/inspect-disallowed-Agent-after.txt" 2>"$OUT/inspect-disallowed-Agent-after.err"
  echo "exit=$?" > "$OUT/inspect-disallowed-Agent-after.exit"
} >> "$OUT/runner.log" 2>&1

python3 - <<'PY'
from pathlib import Path
out = Path("~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0/live/flags")
needles = ("spawn_subagent", "Agent", "subagent")
rows = []
for p in sorted(out.glob("inspect-*.txt")):
    text = p.read_text(errors="replace")
    rows.append({
        "file": p.name,
        "bytes": len(text),
        "has_spawn_subagent": "spawn_subagent" in text,
        "has_Agent_tool": "spawn_subagent" in text or "\nAgent\n" in text or " tool: Agent" in text,
        "spawn_subagent_count": text.count("spawn_subagent"),
        "agent_count": text.lower().count("agent"),
        "lines_with_needle": [ln.strip()[:240] for ln in text.splitlines() if any(n.lower() in ln.lower() for n in needles)][:40],
    })
(out / "inspect-summary.json").write_text(__import__("json").dumps(rows, indent=2) + "\n")
print("inspect-summary written", len(rows))
PY

# 11a --json-schema + one required tool call, n=3
for n in 1 2 3; do
  tok="MARKJSON090_$n"
  echo "$tok" > "$OUT/secret-token-$n.txt"
  prompt="You MUST use a tool. Read the file $OUT/secret-token-$n.txt with read_file or Bash cat. Put the file's exact contents (stripped) in token. Set tool_called true only if you actually called a tool. Do not guess the token. Do not spawn subagents."
  echo "JSONSCHEMA n=$n start $(date -u +%H:%M:%S)" | tee -a "$OUT/runner.log"
  perl -e 'alarm shift; exec @ARGV' 120 grok -p "$prompt" \
    -m grok-4.6 --effort high \
    --json-schema "$SCHEMA" \
    --tools "read_file,run_terminal_cmd" \
    --disallowed-tools Agent \
    --deny Write --deny Edit \
    --cwd "$PWD" \
    > "$OUT/jsonschema-$n.json" 2> "$OUT/jsonschema-$n.err"
  echo "exit=$?" > "$OUT/jsonschema-$n.exit"
  echo "JSONSCHEMA n=$n done $(date -u +%H:%M:%S) exit=$(cat $OUT/jsonschema-$n.exit)" | tee -a "$OUT/runner.log"
done

# 11c --permission-mode dontAsk, n=3, tool-needed artifact via Bash
for n in 1 2 3; do
  art="$OUT/dontask-$n.artifact.txt"
  rm -f "$art"
  prompt="Use the Bash tool to run: echo DONTASK090_$n > $art && echo WROTE_DONTASK090_$n. Then reply with only WROTE_DONTASK090_$n. Do not spawn subagents. The file must exist."
  echo "DONTASK n=$n start $(date -u +%H:%M:%S)" | tee -a "$OUT/runner.log"
  perl -e 'alarm shift; exec @ARGV' 120 grok -p "$prompt" \
    -m grok-4.6 --effort high \
    --permission-mode dontAsk \
    --tools "run_terminal_cmd" \
    --disallowed-tools Agent \
    --deny Write --deny Edit \
    --output-format json \
    --cwd "$PWD" \
    > "$OUT/dontask-$n.json" 2> "$OUT/dontask-$n.err"
  echo "exit=$?" > "$OUT/dontask-$n.exit"
  python3 - <<PY
import json, os
from pathlib import Path
n=$n
out=Path("$OUT")
art=out/f"dontask-{n}.artifact.txt"
env=json.loads((out/f"dontask-{n}.json").read_text() or "{}") if (out/f"dontask-{n}.json").exists() else {}
# envelope may be raw json or nested
def pick(d):
    if not isinstance(d, dict):
        return {}
    return {
        "is_error": d.get("is_error"),
        "num_turns": d.get("num_turns"),
        "stop_reason": d.get("stop_reason") or d.get("stopReason"),
        "session_id": d.get("sessionId") or d.get("session_id"),
        "result_head": str(d.get("result") or d.get("text") or "")[:400],
    }
summary={
    "n": n,
    "exit": (out/f"dontask-{n}.exit").read_text().strip(),
    "artifact_exists": art.exists(),
    "artifact_text": art.read_text() if art.exists() else None,
    "envelope": pick(env) if isinstance(env, dict) else {"type": type(env).__name__},
    "stderr_head": (out/f"dontask-{n}.err").read_text()[:800] if (out/f"dontask-{n}.err").exists() else "",
}
(out/f"dontask-{n}.summary.json").write_text(json.dumps(summary, indent=2)+"\n")
print(json.dumps(summary))
PY
  echo "DONTASK n=$n done $(date -u +%H:%M:%S)" | tee -a "$OUT/runner.log"
done

python3 - <<'PY'
import json
from pathlib import Path
out=Path("~/harness/agent-harness/_dev/plan/herdr-api-skill/research/probes-0.9.0/live/flags")
rows=[]
for n in (1,2,3):
    p=out/f"jsonschema-{n}.json"
    try:
        env=json.loads(p.read_text() or "{}")
    except Exception as e:
        env={"_parse_error": str(e), "_head": p.read_text()[:500] if p.exists() else ""}
    so=env.get("structuredOutput") if isinstance(env, dict) else None
    rows.append({
        "n": n,
        "exit": (out/f"jsonschema-{n}.exit").read_text().strip() if (out/f"jsonschema-{n}.exit").exists() else None,
        "is_error": env.get("is_error") if isinstance(env, dict) else None,
        "num_turns": env.get("num_turns") if isinstance(env, dict) else None,
        "stop_reason": (env.get("stop_reason") or env.get("stopReason")) if isinstance(env, dict) else None,
        "structuredOutput": so,
        "token": (so or {}).get("token") if isinstance(so, dict) else None,
        "tool_called": (so or {}).get("tool_called") if isinstance(so, dict) else None,
        "expected": (out/f"secret-token-{n}.txt").read_text().strip() if (out/f"secret-token-{n}.txt").exists() else None,
        "token_matches_file": None,
        "stderr_head": (out/f"jsonschema-{n}.err").read_text()[:600] if (out/f"jsonschema-{n}.err").exists() else "",
    })
    rows[-1]["token_matches_file"] = rows[-1]["token"] == rows[-1]["expected"] if rows[-1]["token"] and rows[-1]["expected"] else False
(out/"jsonschema-summary.json").write_text(json.dumps(rows, indent=2)+"\n")
print("jsonschema-summary", json.dumps(rows, indent=2)[:1500])
PY

echo "FLAGS_DONE $(date -u +%Y-%m-%dT%H:%M:%SZ)" | tee -a "$OUT/runner.log"
