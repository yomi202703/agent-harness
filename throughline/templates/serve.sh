#!/bin/sh
# lavish view-server の標準起動口(雛形)— 各 repo の .lavish/ にコピーし、既定 port を書き換えて使う。
# 規約: cwd を .lavish に固定して serve.py を呼ぶ(集約 home:8076 が親 dir 名でプロジェクト判定する)。
# port は 8077–19999 から既存 repo と衝突しない番号を選ぶ(8076 は集約 home 専用)。
# 使い方: sh .lavish/serve.sh [port]
cd "$(dirname "$0")" || exit 1
PORT="${1:-8078}"
echo "serve: http://localhost:${PORT}/ root=$(dirname "$(pwd)") 停止: lsof -ti:${PORT} | xargs kill"
exec python3 "$HOME/.claude/skills/throughline/templates/serve.py" "$PORT"
