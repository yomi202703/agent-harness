#!/bin/sh
# Ivy workbench server の起動口 — cwd を .ivy に固定してから立てる(ROOT ずれ防止)。
# ポートは 8090 既定。全体の割当は reference/aggregation.md のポート台帳が一次記述。
cd "$(dirname "$0")"
PORT=${1:-8090}
echo "open http://localhost:$PORT/  — 停止: lsof -ti:$PORT | xargs kill"
exec python3 "$HOME/.claude/skills/ivy/templates/ivy-serve.py" "$PORT"
