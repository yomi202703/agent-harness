#!/bin/sh
# detect.sh ── 正典 detector 表(detectors.md)の existence 系ルールを1発で当てる runner。
# doc-sync の準拠判定 / skill-shape の ship gate が「記憶から grep を狭めるな・表を当てろ」と
# 言う所を、表そのものの実行形にする。候補だけを出し、use-vs-mention と自己参照 FP はモデルが判断する。
# usage:
#   sh detect.sh <file>...            # 指定ファイルに existence 系 detector を当てる
#   sh detect.sh --staged             # staged の追跡テキストに当てる
#   sh detect.sh --jaccard A B        # 2ファイルの語 Jaccard(claude-md の README 重複 sweep 用)
#
# existence 系(この runner が回す): bold-emphasis / em-dash / history-voice / hedging / negative-no-positive。
# pattern の実行形は detector_rules.py が1本だけ持つ ── shape-guard hook も同じ module を回す。
# occurrence/文脈系(weak-in-critical / show-dont-tell)は節構造の判断が要るので runner に載せず、
# detectors.md を読んでモデルが当てる。ゲートではない(常に exit 0)。

set -u
mode="${1:-}"

# --- Jaccard モード(2ファイル語重複)---
if [ "$mode" = "--jaccard" ]; then
  PY="$(command -v python3 || command -v python)"
  [ -z "$PY" ] && { echo "detect: python 不在 ── skip"; exit 0; }
  "$PY" - "${2:-}" "${3:-}" <<'PY'
import re, sys, os
def words(p):
    if not p or not os.path.exists(p): return None
    t = open(p, encoding='utf-8', errors='replace').read().lower()
    return {w for w in re.findall(r'[a-z0-9]{4,}', t)}   # 4文字以上の語
a, b = words(sys.argv[1]), words(sys.argv[2])
if a is None or b is None:
    print('detect: --jaccard は実在する2ファイルが要る'); sys.exit(0)
inter = len(a & b); union = len(a | b) or 1
j = inter / union
flag = ' ← 0.40 超: README 重複の候補(claude-md keep-out で判断)' if j > 0.40 else ''
print(f'detect: 語 Jaccard = {j:.2f}(共通 {inter} / 和 {union}){flag}')
PY
  exit 0
fi

# --- 対象ファイル決定 ---
if [ "$mode" = "--staged" ]; then
  files="$(git diff --cached --name-only --diff-filter=ACM 2>/dev/null)"
else
  files="$(printf '%s\n' "$@")"
fi
files="$(printf '%s\n' "$files" | sed '/^$/d')"
[ -z "$files" ] && { echo "detect: 対象ファイルなし"; exit 0; }

flist="$(mktemp)"
printf '%s\n' "$files" > "$flist"
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "detect: python 不在 ── skip"; rm -f "$flist"; exit 0; }

"$PY" "$(dirname "$0")/detector_rules.py" "$flist"
rm -f "$flist"
exit 0
