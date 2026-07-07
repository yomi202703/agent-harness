# STATUS — Ivy(2026-07-07 token 分析 view 実装時点)

現在地: ivy 単体完結・dogfooding 中。この巡で token 分析 view を偵察6体→yolo e2e で実装・稼働。grill 木は「各項目に疑問(gate)」形へ是正済み(doctrine も修正)。

- 新成果物: scripts/token_report.py(stdlib)→ .ivy/logic-tokens.html。Claude Code の session JSONL(~/.claude/projects ほか)を dedup 集計し報告様式 view に。:8090 で 200・workbench に出る・poll 可。再生成で最新化。
- 判明した実数: 総 10.99B token・cache 読取 97%・概算 $9K(2242 session・2026-05-09〜07-07)。素朴集計 24.4B は streaming 重複で膨張していたのを message.id dedup で是正。「文脈再読が支配項」が数字で裏づいた。
- token 削減の実施(fold-worker 含む)は Deferred(D-token-fix・log 蓄積後)。分析基盤=この view が P0 の到達点。
- 直近 Active: rebake を grill 資料にも通す(P0)/ workbench 直し・命名規則・logic テンプレ retire(P1)/ chat-sidebar・repo-finder 実装(P2・設計固まり済)/ doc の decision→grill 改名(P2)。
- genre 命名決着済み: grill / logic / review(decision 呼称は捨てる)。
- serve :8090 稼働・watcher 稼働(harness 追跡・logic-tokens.strikes.md を watch-list に追加済み)。
- 並行 stream あり。git root=~/.claude に別 stream の未 commit 削除5件(narrative 1件含む・doctrine 反)は owner 判断待ちで未処理。
