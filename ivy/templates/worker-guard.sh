#!/bin/sh
# ADE worker の PreToolUse hook(canonical はこの templates/ ファイル・hook-settings.json から絶対パス参照)。
# 禁止線=生きた workbench/daemon/view server/ttyd の kill/再起動/ポート奪取を exit 2 で block。
# 判定は下の python 正規表現(誤検出は保守側に倒す)。
exec python3 -c '
import json
import re
import sys

try:
    data = json.loads(sys.stdin.read())
except Exception:
    sys.exit(0)

if data.get("tool_name") != "Bash":
    sys.exit(0)

cmd = data.get("tool_input", {}).get("command", "") or ""

A = re.search(r"tmux\s+kill-(server|session)", cmd)
K = re.search(r"\b(kill|pkill|killall|fuser)\b", cmd)
T = re.search(r"(daemon\.pid|ivy-ade|ivy-serve|ttyd|serve\.sh)", cmd)
P = re.search(r"\b(8123|807[6-9]|808[0-2]|809[0-9])\b", cmd)
KP = re.search(r"kill-port", cmd)
S = re.search(r"(^|[;&|]\s*)(sh|bash|zsh|source|\.)\s+\S*serve\.sh\b", cmd)

if A or (K and T) or (K and P) or (KP and P) or S:
    sys.stderr.write("ivy 禁止線: 生きた workbench/daemon/view server/ttyd(:8076-:8082, :809x, :8123)の kill/再起動/ポート奪取は worker には禁止。必要なら何に詰まったかを出力に書いてターンを終えること(main が拾う)。\n")
    sys.exit(2)

sys.exit(0)
'
