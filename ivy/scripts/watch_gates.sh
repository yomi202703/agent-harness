#!/bin/sh
# gate watcher(bridge v3・2026-07-09)── worker の質問(decision gate)で main を起こす。
# 見張るのは「escalated=0(= main の triage 待ち)」の pending gate だけ:
#   worker が ask → gate が立つ → この script が exit(exit=通知パターン・watch_strikes と同じ)
#   → main が起きて triage: 枠の問題なら /gate/escalate(木に出る・owner の刺しで v2 が自動 resolve)、
#     それ以外は main が /gate/resolve でベスト案を即答。
# 起動: harness 追跡の background task で(nohup 切り離し禁止 ── 沈黙する)。
# スコープ: :8090 の ivy-serve 経由の ADE daemon ただ1つ(cross-repo の列挙はしない)。
while true; do
  N=$(curl -s -m 5 'http://localhost:8090/api/ade/gates?status=pending&escalated=0' \
      | python3 -c "import json,sys; print(len(json.load(sys.stdin)['gates']))" 2>/dev/null)
  if [ -n "$N" ] && [ "$N" != "0" ]; then
    echo "WAKE: triage 待ちの gate が $N 件"
    curl -s -m 5 'http://localhost:8090/api/ade/gates?status=pending&escalated=0' \
      | python3 -c "import json,sys; [print('-', g['id'], '|', g['question'][:120]) for g in json.load(sys.stdin)['gates']]" 2>/dev/null
    exit 0
  fi
  sleep 10
done
