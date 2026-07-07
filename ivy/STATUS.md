# STATUS — Ivy(2026-07-07 4巡目 grill 畳み時点)

現在地: ivy 単体完結済み・dogfooding 中。この巡で grill 木を「TODO の焼き直し」から「各項目に疑問(gate)をぶら下げる」形へ是正し(owner「1つ1つの todo に疑問を」・doctrine も修正)、owner の一括回答を畳んだ。owner 評「tree の精度は非常に良い」。

- 木の是正: reference/decision-genre.md に「実行キューの木」節・SKILL.md に1条。疑問符付き言い換え=失敗、各項目に危うい前提を刺す。
- 方向転換(この巡): fold-worker は難易度で Deferred → 代わりに「軽い token 削減案」を Active P0 に。genre 名は grill/logic/review に決着(decision 呼称は捨てる)。repo-shape は repo-shape 側へ移設。multisession は Deferred(当面 1 workbench 1 port)。
- 設計固まり実装可へ: chat-sidebar(イベント駆動・独立送信ボタン・返信はサイドバー)、repo-finder(VSCode 型の階層ツリー)。
- rebake: owner が「rebake とは」を要説明 → grill への rebake は実質「刺し層 gen 張替」のみ・育てた中身は壊れないと確認。直前1版の緑 diff want を新規。
- serve: :8090(ivy)稼働。watcher 稼働(harness 追跡)。
- 並行書き手あり(別 stream)。git root=~/.claude に別 stream の未 commit 削除5件(handoffs 完了分・narrative 1件)── narrative 削除は doctrine 反、owner 判断待ちで未処理。
