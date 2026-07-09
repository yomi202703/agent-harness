# steer の Enter 落ち ── owner の刺しが worker composer に未送信で滞留(3/3 再現)

- 症状: 2026-07-09 15:0x、owner が ADE 経由で worker 3体(w4/w6/w7)へ送った steer テキストが、3体とも claude composer に「入力済み・未送信」のまま滞留。worker は既に作業完了・報告送信済みで idle だったため、owner の指示(「残骸なしなら畳んでいい」「plan-next.html を今 migrate して」「併走 session に architecture.md:32 の修正を伝えて」)が届かず停止していた。
- 検出: main(展開 session)が「終わってないのか」の督促で tmux capture-pane を読み、❯ 行に3体とも文が残っているのを発見。`tmux send-keys Enter` の手動送出で3通とも配達され、w6 は migrate 作業を開始した。
- 仮説(未検証): steer 経路の「-l 送信+別 Enter」の Enter 側が落ちている(既知の落とし穴: 自由テキストは -l と Enter を分けて送る必要 ── _dev/architecture.md tmux 実装の要点)。owner が ADE chat composer から送った場合は daemon /steer(or /api/agentsend)の送出列が疑わしい。owner が ttyd 端末に直接タイプして Enter を押さなかった可能性も残る(3/3 で同時に起きた点は機構側を示唆)。
- 影響: worker が完了後の追加指示を受け取れず「終わっているのに終わっていない」状態に見える。督促が無ければ無期限に滞留。
- 対処(暫定): main が capture-pane で ❯ 行の滞留を検知したら Enter を送出。恒久修正は ADE を作業中の stream が /steer 送出列を実測して直す(このファイルは症状台帳 ── 修正しても消さない)。
