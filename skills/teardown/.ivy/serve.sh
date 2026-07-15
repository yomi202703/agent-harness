#!/bin/sh
# Ivy view server の起動口 — cwd を .ivy に固定してから立てる(ROOT ずれ防止)。
# この repo(teardown skill)の割当ポート = 8082(台帳 = ivy reference/aggregation.md)。
cd "$(dirname "$0")"
PORT=${1:-8082}
echo "open http://localhost:$PORT/  — 停止: lsof -ti:$PORT | xargs kill"
exec python3 "$HOME/.claude/skills/ivy/templates/ivy-serve.py" "$PORT"
