#!/bin/sh
# Ivy workbench server の起動口 — cwd を .ivy に固定してから立てる(ROOT ずれ防止)。
# ポートは 8090 既定(8076 は集約 home 専用・8077〜8082 は各 repo の view server が使用中)。
cd "$(dirname "$0")"
PORT=${1:-8090}
echo "open http://localhost:$PORT/  — 停止: lsof -ti:$PORT | xargs kill"
exec python3 "$HOME/.claude/skills/ivy/templates/ivy-serve.py" "$PORT"
