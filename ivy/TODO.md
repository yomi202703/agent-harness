# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/decision-genre.md)。

## Active(優先順)
- P0 token 消費の分析 view: 受動 capture は不要 ── Claude Code が `~/.claude/projects/<cwd>/*.jsonl` に全ターンの usage(in/out/cache token・model・時刻・cwd)を永続化済み(既に 2236 セッション)。ccusage が同 JSONL を読む実績あり。ivy 側は stdlib で JSONL を集計→view にするだけ。残る決定: 粒度(セッション/日次)・cost 併記・logic か review か(Q-tk-place)。OTEL native export は外部スタック要で不採用(Q-tk-otel)。
- P0 rebake を grill 資料にも通す: 実質=刺し層(canonical)の gen 張替④のみ(grill は逐語/鮮度/日付を持たない)。育てた中身は壊さない。
- P1 更新1個前の版を緑 diff で見せる(それ以前は保持不要・owner)。
- P1 workbench 直し: (a)リロードで開いていた資料を維持 (b)「grill」ラベル撤去 (c)D&D で絶対パスを自由記述へ挿入 (d)xlsx/pdf をダブルクリックで外部 open。
- P1 命名規則を実装/規約化: `<repo>-<genre>-<yyyymmdd>`・genre = grill/logic/review・日付は初回のみ固定。
- P1 logic テンプレ retire(見本=logic-ivy)+ reference/ に「不整合更新(旧様式 view の移行手順)」.md を新設。過渡期の不整合は許容(owner)。
- P2 chat-sidebar 実装(設計固まった): agent 発話を右サイドバーへ・イベント駆動表示・チャット面に独立した送信ボタン・返信はサイドバーから。実現で per-page Q&A 廃止。
- P2 repo-finder 実装(設計固まった): repo 選択を VSCode/Cursor 型の階層フォルダツリーに(今は1列平ら)。
- P2 doc の「decision genre」→「grill」改名(SKILL.md・reference・architecture・CLAUDE.md・命名決着済み)。

## Deferred
- token 削減の lever 分析と実施(fold-worker 含む具体策の選定)。[token 消費ログがたまってから]
- fold-worker 化(常駐→使い捨て worker)。[log がたまり lever 分析で必要と出たら / owner 号令] — 保留疑問: cold 畳みの正しさ・cache 失効が支配項か実測・最小セット境界・二重畳みロック。
- 複数セッション/複数 repo(ポートと poll の分離)。[1 workbench 1 port で不足が出たら] — 当面 1 workbench=1 port。
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- review genre(判定結果一覧・1ページ)の設計 grill。[logic 図完了後に owner が切る]
- xlsx/pdf のページ内表示。[外部アプリ運用で不足が出たら]
- bugs/ 全 repo 必須の global 反映。[owner 号令]
- 「機構更新=関連ドキュメント同時更新」の規約の置き場。[owner が置き場を決める]
- 別 repo への開放。[Active 完走 + TODO が横断展開以外空]
- 他プロジェクトの .lavish→.ivy 一斉改名。[各 repo の stream が着手 or owner 横断号令]
