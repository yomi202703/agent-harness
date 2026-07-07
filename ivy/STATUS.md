# STATUS — Ivy(2026-07-07 Active backlog 一括実装時点)

現在地: ivy 単体完結・dogfooding 中。owner「全部やって・yolo e2e」を受け、残 Active をこの巡で一括実装。唯一の未完は prev-diff(表示機構の1決め待ち)。

- 実装済み(この巡・各 commit・全て :8090 で検証): rebake を全 genre 対応 / workbench 直し4件 / 命名規則明記 / logic テンプレ退役+migration.md / genre 改名 decision→grill / chat-sidebar(右 overlay・agent-chat.md/strikes)/ repo-finder(階層ツリー)。
- token 分析 view(前巡): scripts/token_report.py → .ivy/logic-tokens.html(総 10.99B・cache 読取 97%・$9K)。
- prev-diff も完了 ── owner がチャットで「何が変わったか理解する専用 UI が欲しい」と再定義。git を版の保管庫に /api/viewdiff で前版比較、右ペイン「差分」ボタン(grill はノード単位 追加緑/変更黄/削除赤、report は行 diff)。→ Active backlog 完走(残は Deferred のみ)。
- 器の現況: genre = grill/logic/review。live view = decision-ivy-dogfooding(grill)・logic-ivy・logic-tokens。workbench に 💬 チャット面と Repos ツリーが増えた。watcher は agent-chat.strikes.md も監視。
- Deferred: token 削減の実施(fold-worker 含む・log 蓄積後)/ multisession / genre 表示 / review genre / xlsx 内表示 / bugs global / 別 repo 開放 / .lavish→.ivy 改名。
- serve :8090 稼働・watcher 稼働(harness 追跡)。
- 並行 stream あり。git root=~/.claude に別 stream の未 commit 削除5件(narrative 1件含む・doctrine 反)は owner 判断待ちで未処理。
