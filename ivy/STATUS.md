# STATUS — Ivy(2026-07-07 3巡目畳み後)

現在地: dogfooding 3巡目を畳んだ。優先順が owner 確定 ── ①fold-worker ②rebake decision 対応 ③ivy logic 図 ④doctrine 反映 ⑤repo-shape ⑥添付直し2件。真実は TODO.md。

- poll 沈黙障害を検出・修正: watcher の nohup 切り離し起動で exit が session に通知されなかった(bugs/2026-07-07_watcher-wake-silent.md)。watcher は harness 追跡の background task で起動する(CLAUDE.md 更新済み)。恒久解 = fold-worker 化(P0)。
- 物理 fold: 方向確定(decision-physical-fold・凍結はまだ)── grill-me/throughline の機構は ivy へ吸収し捨てる、方法論のみ残す、構造は ai-wiki 型。throughline の SKILL.md は整形済み(b7dfc8f)、grill-me は ivy 集中のため未着手のまま。トリガ = logic 図完了後。
- won't-do: prompts 編集(readonly 十分)。xlsx/pdf ページ内表示は Deferred(当面ダブルクリック→外部アプリ、の配線を Active ⑥で)。
- serve: :8090(ivy)・:8078(lab)・:8079(throughline)稼働中。木は3巡目反映済み(履歴先頭・平易化・凡例削除・genre 説明常設)。
- 並行書き手あり: 同 repo に別 stream(fold-worker retro を commit した session)。strikes の二重畳み競合に注意。
