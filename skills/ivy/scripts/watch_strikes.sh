#!/bin/sh
# watch_strikes.sh [workspace-or-repo-dir]
#
# 自 repo の「1つの」ワークスペースの空 strikes だけを見張る standing watcher。
# 空でなくなったら exit する ── harness 追跡の background task(Bash run_in_background)
# として起動すること。exit=起床。nohup 等で切り離すと exit が session に通知されず
# 沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。
#
# スコープは「単一ディレクトリ・maxdepth 1」に構造的に固定されている ── ここが肝。
# HOME 横断の列挙は一切しない。よって次 session が散文指示を誤読しても、他 repo の
# strikes を横取りして起こすことは起きない(bugs/2026-07-07_cross-repo-watcher-wake.md)。
# view/write-back は既に origin/ROOT で repo 分離済み。漏れていた wake 層だけをここで閉じる。
#
# 引数なし → この script が属する ivy skill 自身の .ivy を見張る(ivy dogfooding 用)。
# 引数あり → その repo(ルート or .ivy/.lavish)の workspace を見張る。各 repo の session が
#            自分の workspace を渡して起動する ── これで repo ごとに完全独立。

set -eu

SELF_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)

if [ "${1:-}" != "" ]; then
  WS=$1
  case $(basename "$WS") in
    .ivy|.lavish) : ;;                                   # 既に workspace
    *) if [ -d "$WS/.ivy" ]; then WS="$WS/.ivy";
       elif [ -d "$WS/.lavish" ]; then WS="$WS/.lavish"; fi ;;
  esac
else
  WS="$SELF_DIR/../.ivy"                                 # ivy skill 自身の workspace
fi
WS=$(CDPATH= cd -- "$WS" && pwd)                          # 正規化(存在しなければここで失敗)

# snapshot 比較方式(2026-07-08 是正・bugs/2026-07-08_watcher-snapshot-blindspot.md)。
# 旧方式は「開始時点で空」の file 一覧を固定していたため、非空のまま watcher が立つと
# その file は畳まれて空に戻っても永遠に watch されず、次の刺しで起きなかった。
# 今方式: 開始時点で非空の file はその中身(cksum)ごと記録し、
# 「非空 かつ 開始時点の中身と違う」file が1つでも出たら exit(=起床)。
#   - 空→非空(新しい刺し)        → 起きる
#   - 非空開始→畳まれて空→次の刺し → 起きる(中身が変わる)
#   - 非空開始のまま変化なし        → 起きない(startup で畳む対象・従来どおり)
SNAP="$WS/.watch-snap"
: > "$SNAP"
for f in "$WS"/*.strikes.md; do
  [ -e "$f" ] || continue          # glob 不一致(strikes ゼロ)を素通り
  [ -s "$f" ] || continue
  printf '%s %s\n' "$(cksum < "$f")" "$f" >> "$SNAP"
done

while :; do
  for f in "$WS"/*.strikes.md; do
    [ -e "$f" ] || continue
    [ -s "$f" ] || continue
    line="$(cksum < "$f") $f"
    grep -Fqx "$line" "$SNAP" || exit 0
  done
  sleep 3
done
