#!/bin/sh
# watch_idle.sh ── worker のターン終端(idle)で main を起こす standing watcher。
#
# ADE worker は完了/質問を専用コマンドで報せない(preamble から ask/worker_done protocol を
# 撤去・2026-07-09 夜5)。代わりに Claude Code の Stop hook が worker を 'waiting' 状態にする
# ── これが「出力が終わった所」。この script は ADE daemon の state を poll し、新たに
# 'waiting'/'permission' へ落ちた worker が出たら exit(=起床・watch_strikes と同じ通知パターン)。
# main は起きて、その worker の transcript(会話 = /api/ade/transcript)と worktree 差分
# (/api/ade/agentdiff・gitops)を読み、adopt / 追加指示 / 出力中の質問への回答 を判断する。
# worker_done も ask も要らない ── ターンの終わりそのものが信号。
#
# 起動: harness 追跡の background task で(Bash run_in_background)。nohup 切り離し禁止
#       ── exit が session に通知されず沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。
# スコープ: :8090 の ivy-serve 経由の ADE daemon ただ1つ(cross-repo の列挙はしない)。
#
# 再arm: main が対象 worker を adopt→cleanup すれば state から消える。追加指示を出せば
#        working へ戻り、次の waiting は新しい at になって再び起きる。snapshot は (handle at) で
#        「同じ終端」を二度起こさない(watch_strikes の cksum-snapshot と同型)。
#   - working→waiting(ターン終了・新しい at) → 起きる
#   - 開始時点で既に waiting のまま変化なし     → 起きない(main が startup で拾う対象)
#   - adopt 後 cleanup で agent 消滅            → state から抜ける(再arm クリーン)

set -eu
STATE_URL='http://localhost:8090/api/ade/state'
SNAP="${TMPDIR:-/tmp}/ivy-idle-snap.$$"
CUR="${TMPDIR:-/tmp}/ivy-idle-cur.$$"
trap 'rm -f "$SNAP" "$CUR"' EXIT

# 現在 waiting/permission な worker を "handle at" 一行ずつ書き出す。
# daemon 停止・非 JSON・空は静かに空出力(=起こさない)。
snap_to() {
  curl -s -m 5 "$STATE_URL" 2>/dev/null | python3 -c '
import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
for a in d.get("agents", []):
    if a.get("state") in ("waiting", "permission"):
        print(a.get("handle", ""), a.get("at", ""))
' > "$1" 2>/dev/null || : > "$1"
}

snap_to "$SNAP"
while :; do
  snap_to "$CUR"
  woke=0
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    grep -Fqx "$line" "$SNAP" || woke=1
  done < "$CUR"
  if [ "$woke" = 1 ]; then
    echo "WAKE: worker がターンを終えた(idle) ── transcript+差分を読んで triage"
    cat "$CUR"
    exit 0
  fi
  sleep 5
done
