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
# stall 検知: working のまま at(hook イベント時刻)が STALL_MIN 分以上更新されなければ
# 「ターンが終わらない stall(loop/長考)」とみなして起こす(idle とは別の WAKE 文面)。
#
# 並列 main(OWNER): main が2 session 以上並走する時は、spawn の body.owner に自分の tag を
# 入れ、watcher を `OWNER=<tag> sh scripts/watch_idle.sh` で張る ── 自分の worker だけで起きる。
# OWNER 未設定なら全 worker で起きる(単独 main の従来挙動・unowned worker はこちらが拾う)。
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
STALL_MIN="${STALL_MIN:-30}"
export STALL_MIN
trap 'rm -f "$SNAP" "$CUR"' EXIT

# 現在 waiting/permission な worker を "handle at" 一行、working のまま STALL_MIN 分
# 無イベントな worker を "handle at stall" 一行ずつ書き出す。
# daemon 停止・非 JSON・空は静かに空出力(=起こさない)。
snap_to() {
  curl -s -m 5 "$STATE_URL" 2>/dev/null | python3 -c '
import json, os, sys, time
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(0)
now_ms = time.time() * 1000
stall_min = float(os.environ.get("STALL_MIN", "30"))
# OWNER フィルタ(並列 main・2026-07-10): OWNER 設定時は terminals 台帳の owner が一致する
# worker だけ対象(owner 無し=unowned も除外)。未設定なら従来どおり全 worker(後方互換)。
owner = os.environ.get("OWNER", "")
owners = {t.get("handle"): t.get("owner") for t in d.get("terminals", [])}
for a in d.get("agents", []):
    if owner and owners.get(a.get("handle")) != owner:
        continue
    state = a.get("state")
    if state in ("waiting", "permission"):
        print(a.get("handle", ""), a.get("at", ""))
    elif state == "working" and (now_ms - a.get("at", now_ms)) > stall_min * 60 * 1000:
        print(a.get("handle", ""), a.get("at", ""), "stall")
' > "$1" 2>/dev/null || : > "$1"
}

snap_to "$SNAP"
while :; do
  snap_to "$CUR"
  woke=0
  woke_idle=0
  woke_stall=0
  while IFS= read -r line; do
    [ -n "$line" ] || continue
    if ! grep -Fqx "$line" "$SNAP"; then
      woke=1
      case "$line" in
        *" stall") woke_stall=1 ;;
        *) woke_idle=1 ;;
      esac
    fi
  done < "$CUR"
  if [ "$woke" = 1 ]; then
    [ "$woke_idle" = 1 ] && echo "WAKE: worker がターンを終えた(idle) ── transcript+差分を読んで triage"
    [ "$woke_stall" = 1 ] && echo "WAKE: worker が working のまま ${STALL_MIN}分 無イベント(stall) ── 覗いて loop/詰まりを確認"
    cat "$CUR"
    exit 0
  fi
  sleep 5
done
