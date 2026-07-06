#!/bin/sh
# この .lavish の標準起動口 — cwd を .lavish に固定して serve.py を呼ぶ(雛形: throughline/templates/serve.sh)。
# 使い方: sh .lavish/serve.sh [port]
cd "$(dirname "$0")" || exit 1
PORT="${1:-8082}"
echo "serve: http://localhost:${PORT}/ root=$(dirname "$(pwd)") 停止: lsof -ti:${PORT} | xargs kill"
exec python3 "$HOME/.claude/skills/throughline/templates/serve.py" "$PORT"
