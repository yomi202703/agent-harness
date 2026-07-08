# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre 実証の続き ── 1号(akatsuki 心情の木)は焼き済み・リンク設計まで刺しが1周。残り=本丸4問(同意止まり/不安混在/相づち固定/端)への owner の刺し→判定基準へ畳む→genre 作法を reference/review-genre.md に凍結。
- P0 ADE = orca 丸パクリの在庫消化(owner 常設命令 2026-07-08「丸パクリで OK・途中で止めるな」)── 済: 実行系逐語移植・IDE 型 UI(transcript/Projects 階層/タブ群/ファイルツリー/browser)・Automations・Cmd+J palette・attention glow・inbox・md エディタ・追いシェル・auto-title。残在庫(上から順に消化・完了ごと commit・報告で止めない): ①diff comments(diff 行に注記→agent に渡す) ②複数 provider(codex/gemini の spawn コマンド選択) ③QuickOpen(ファイル名 fuzzy・Cmd+P) ④agent 間 handoff(orca の handoff message 型) ⑤worktree カードに files-changed バッジ ⑥git 操作面(stage/commit/push を UI から) ⑦hook permission→クイックキー自動応答 ⑧依存 DAG を実 agent で1周 ⑨drift guard 実発火確認。
- P1 専用シェル(localhost ブラウザ)── 方向確定+hotaru は無視して OK(owner)。順序は任された→ ADE の中身の後(そのまま載る)。scope=webview+xterm.js・Tabby 機能移植(workspace タブ/glow/IME fix)・ペイン tear-out。
- P1 複数 repo 並行の実証 ── 器は充足済み。akatsuki pilot で半分実証中(view 焼き・刺し・畳みが cross-repo で1周済み)。残り=akatsuki 側 session との共存(watcher の引き継ぎ)。
- P2 fan-out 比較の実戦1周 ── 隔離バグ修正済みの状態で、本物のタスクを2〜3体で並走→compare→採用→回収。ADE 再設計の入力(痛み拾い)を兼ねる。

## Deferred
- token 削減の lever 分析と実施。[token 消費ログ(logic-tokens)がたまってから]※畳み係の外注(fold-worker)は won't do(decisions 2026-07-08)── 受動 log の蓄積だけ続ける。
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- xlsx/pdf のページ内表示の磨き(表示自体は実装済)。[実運用で不足が出たら]
- bugs/ 全 repo 必須の global 反映。[owner 号令]
- 「機構更新=関連ドキュメント同時更新」の規約の置き場。[owner が置き場を決める]
- 別 repo への開放。[Active 完走 + TODO が横断展開以外空]
- 他プロジェクトの .lavish→.ivy 一斉改名。[各 repo の stream が着手 or owner 横断号令]
