#!/bin/sh
# 朝の go/no-go を1コマンドに畳む ── Tauri binary Channel の e2e throughput を実測する。
#
# なぜ script 化: 無人 session は WebView が document.hidden=true(画面ロック/スリープ)で
# WebKit が background throttle するため、e2e の実数は「可視デスクトップの owner」しか測れない。
# 加えて bench harness は /tmp/ivy_pty_bench.txt を cat するが自分では作らない(worker の
# file_bytes:0 事故の因)── ここで必ず用意する。
#
# 使い方(owner の awake なデスクトップで):
#   sh skills/ivy/tauri/measure.sh
# 開いた window を数十秒 前面・可視のまま置く。自動で bench を走らせ BENCH_RESULT.json を書き、
# 終了して verdict を印字する。
set -eu

HERE=$(cd "$(dirname "$0")" && pwd)
APP="$HERE/src-tauri/target/release/bundle/macos/ivy-pty-poc.app"
RES="$HERE/BENCH_RESULT.json"
BENCH_FILE=/tmp/ivy_pty_bench.txt
DBG=/tmp/ivy_dbg.log

echo "== 1) bench ファイル用意(~100MB)=="
if [ ! -f "$BENCH_FILE" ] || [ "$(wc -c < "$BENCH_FILE")" -lt 90000000 ]; then
  yes "The quick brown fox jumps over the lazy dog 0123456789 ABCDEFGHIJKLMNOPQRSTUVWXYZ" \
    | head -c 104857600 > "$BENCH_FILE"
fi
echo "   $BENCH_FILE = $(wc -c < "$BENCH_FILE") bytes"

echo "== 2) 前回結果/ログを掃除・autobench を arm =="
rm -f "$RES" "$DBG"
touch /tmp/ivy_autobench

echo "== 3) app をビルド(無ければ)=="
if [ ! -d "$APP" ]; then
  ( cd "$HERE" && [ -d node_modules ] || npm install )
  ( cd "$HERE" && cargo tauri build --bundles app )
fi
[ -d "$APP" ] || { echo "FAIL: app が見つからない($APP)"; rm -f /tmp/ivy_autobench; exit 1; }

echo "== 4) 起動 ── window を可視・前面のまま置いてください =="
open "$APP"

echo "== 5) 結果待ち(最大 90s)=="
i=0
while [ $i -lt 30 ]; do
  sleep 3; i=$((i+1))
  [ -f "$RES" ] && break
done

pkill -f ivy-pty-poc 2>/dev/null || true
rm -f /tmp/ivy_autobench

echo
echo "== document.hidden(計測が有効か)=="
HIDDEN=$(grep -o 'hidden=[a-z]*' "$DBG" 2>/dev/null | head -1 | cut -d= -f2 || echo unknown)
echo "   boot hidden=$HIDDEN"
FLIPS=$(grep -c 'visibilitychange' "$DBG" 2>/dev/null || echo 0)
echo "   run 中の visibility 遷移: $FLIPS 回"
grep 'visibilitychange' "$DBG" 2>/dev/null | sed 's/^/     /' || true
if [ "$HIDDEN" = "true" ] || [ "${FLIPS:-0}" -gt 0 ]; then
  echo "   >> window が run 中に hidden になった(または boot 時点で hidden)= WebKit throttle。数字は無効。"
  echo "   >> Tauri window を前面・可視のまま離さず(端末に戻らない)もう一度 sh measure.sh"
  HIDDEN=true
fi

echo
echo "== BENCH_RESULT.json =="
if [ -f "$RES" ]; then
  cat "$RES"
  E2E=$(grep -o '"channel_e2e_mbps": *[0-9.]*' "$RES" | grep -o '[0-9.]*$')
  echo
  echo "== verdict =="
  # 目安: e2e ≥ 50 MB/s なら interactive に十分(バースト build/cat も詰まらない)。
  #       node-pty+Electron 級 = おおむね数十〜100+ MB/s。
  if [ "$HIDDEN" = "true" ]; then
    echo "   INVALID(throttle)── 上記の通り可視状態で再計測を"
  else
    awk -v v="$E2E" 'BEGIN{ if (v+0 >= 50) print "   GREEN: e2e " v " MB/s ── T1(端末を Channel へ)へ進んでよい";
                            else if (v+0 >= 20) print "   AMBER: e2e " v " MB/s ── 実用可だが T1 で coalesce(frame 毎まとめ write)を初手から入れる価値";
                            else print "   RED: e2e " v " MB/s ── plan の代替(frame coalesce / Rust unix socket)を先に検討" }'
  fi
else
  echo "   FAIL: BENCH_RESULT.json が出なかった。$DBG を確認:"
  cat "$DBG" 2>/dev/null || echo "   (dbg ログ無し ── app が起動していない可能性)"
fi
