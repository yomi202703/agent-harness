# STATUS — Ivy(2026-07-07 セッション・wake 独立化後)

現在地: ivy 単体完結・dogfooding 中。Active backlog 完走済み。今セッションは cross-repo poll 横取りの是正が主。wake 層を repo ごとに完全独立へ。残 Active は空(残は Deferred のみ)。

- wake 独立化(本セッション): ivy watcher が別 repo(lab_akatsuki の meigara grill)の刺しで起きる bug を是正。原因は session 開始手順の「HOME 全体の空 strikes を見張れ」。view/write-back は既に origin/ROOT で分離済みで、漏れは wake だけ。owner 決定=wake だけ閉じる(view 集約は残す)+スコープをコードに焼く。scripts/watch_strikes.sh 新設(自 workspace 1ディレクトリ・maxdepth 1・構造的に他 repo を見張れない)。CLAUDE/SKILL/poll-mechanism の watcher 記述を差し替え。検証済み(watch-list は自 .ivy のみ・自 strikes で起床)。bugs/2026-07-07_cross-repo-watcher-wake.md・decisions 2026-07-07。
- チャット面(.ivy/agent-chat.md)は追記のみ(POST /api/chatappend)。実地で往復稼働。
- 差分 view: 基準は「前回見た版」(<name>.seen.html・gitignore)。commit 基準にしない(owner 指摘)。右ペイン「差分」+「既読にする」。CORS(127.0.0.1 vs localhost)修正済み。
- 器: genre = grill/logic/review。live view = decision-ivy-dogfooding(grill)・logic-ivy・logic-tokens。
- Deferred: token 削減の実施(fold-worker 含む・log 蓄積後)/ multisession / genre 表示 / review genre / xlsx 内表示 / bugs global / 別 repo 開放 / .lavish→.ivy 改名 / 他 repo の session prose を watch_strikes.sh へ寄せる横断展開。
- serve :8090 稼働・watcher 稼働(scripts/watch_strikes.sh・自 .ivy scope・harness 追跡・1本)。
