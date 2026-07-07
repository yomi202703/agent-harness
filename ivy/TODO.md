# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。

## 要望・設計中(TODO に無い要望はここと grill 木に集約)
- agent チャット面: agent の発話を workbench 右サイドバー(左と同様に開閉・新発話で popup)に出す ── owner「もう端末を見ない想定」。実装前に設計 grill(発話の届け方=focus 復帰 vs polling・popup は「常時見に行く層は作らない」既定と衝突)。実現したら per-page Q&A は廃止。[grill 木 O-chat-sidebar]
- repo 選択を Finder 形式(フォルダを選ぶ)に ── 今はトグル/ドロップダウン。[grill 木 O-repo-finder]
- 複数セッション/複数 repo 運用の設計: ポート(serve.sh [port] で可変・workbench は集約1つで足りるか)と poll 分離(view→配信 server の /save で repo 別に分かれる・二重畳みは同一 strikes を2セッションが見張る時)。[grill 木 O-multisession]

## Active(優先順)
- P0 fold-worker 化: watcher の起床先を常駐 session から使い捨て headless run(claude -p・sonnet/opus)へ(owner「最優先」)。起床漏れ(bugs/2026-07-07_watcher-wake-silent.md)の恒久解も兼ねる。
- P0 rebake.py を decision view(.stamp なし)にも通す(owner「優先度高め」)。
- P1 workbench の直し(2026-07-07 logic-ivy 自由記述): (a) リロードで開いていた view を維持(今は先頭 = dogfooding に戻る) (b) pane head の「grill」ラベル削除(常時 grill で不要) (c) 添付 = D&D したら絶対パスだけ自由記述に挿入する設計で十分(今は box に落とせない) (d) xlsx・pdf 等をダブルクリックで外部アプリ(open)で開く。
- P2 logic genre のテンプレを報告様式へ: 旧 templates/logic.html(抽象図)を retire し、.ivy/logic-ivy.html を見本に据える(owner「図解でなく一見性資料」・logic-genre.md 更新済み)。
- P2 html 命名規則の統一: `<repo>-<genre>-<yyyymmdd>`(owner 提案)。genre 名は logic/decision/review(旧 throughline/grill/reviewserver の対応を注記)。
- P2 repo-shape を磨く(owner「先にやるべきかも」)。

## Deferred
- review genre(判定結果一覧・1ページ)の設計 grill。[logic 図完了後に owner が grill を切る(owner「あとで grill 対象に」)]
- xlsx/pdf のページ内表示。[外部アプリで開く運用で不足が出たら(owner「もっと後回し」)]
- bugs/ 全 repo 必須の global 反映。[owner が再開を号令したら]
- 「機構更新=関連ドキュメント同時更新」の規約化の置き場。[owner が置き場を決めたら]
- 別 repo への開放(乾き条件 = Active 完走 + TODO が横断展開以外空)。[乾き条件が満ちたら]
- 他プロジェクトの .lavish→.ivy 改名(別パス): hotaru・lab_akatsuki・agentic-engineering 等6 repo・稼働 server 2つを止めて行う。ivy 本体は両対応で動くので機能上は不要・grep 削減のため。[各 repo の stream が着手 or owner が横断号令]
