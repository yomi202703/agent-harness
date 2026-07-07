# STATUS — Ivy(2026-07-07 セッション終盤・4-skill 整備後)

現在地: ivy 単体完結・dogfooding 中。Active backlog 完走済み。今セッションで token 分析 view・rebake 全 genre 化・workbench 直し4件・命名規則・logic テンプレ退役+migration・genre 改名 decision→grill・chat-sidebar・repo-finder・差分 view を実装。残 Active は空(残は Deferred のみ)。

- チャット面(.ivy/agent-chat.md)は追記のみ(POST /api/chatappend)。実地で往復稼働。
- 差分 view: 基準は「前回見た版」(<name>.seen.html・gitignore)。commit 基準にしない(owner 指摘)。右ペイン「差分」+「既読にする」。CORS(127.0.0.1 vs localhost)修正済み。
- 器: genre = grill/logic/review。live view = decision-ivy-dogfooding(grill)・logic-ivy・logic-tokens。
- 整備パス(skill-shape/repo-shape/claude-md): SKILL.md 整形・attachments と *.seen.html を gitignore・ツリー firewall 確認・CLAUDE.md の stale 3行修正(chat面実装済み・fold の日付除去・handoff ポインタ path 訂正)。
- 別 stream の未 commit 削除5件は復元した(frozen narrative + live 参照ありの handoff ── 削除は doctrine 破壊)。作業ツリー clean。
- Deferred: token 削減の実施(fold-worker 含む・log 蓄積後)/ multisession / genre 表示 / review genre / xlsx 内表示 / bugs global / 別 repo 開放 / .lavish→.ivy 改名。
- serve :8090 稼働・watcher 稼働(harness 追跡・1本)。
