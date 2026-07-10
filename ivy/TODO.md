# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre ── 器の実装は完了(1号 = akatsuki 判定の review 木を焼き済み・リンク設計の刺しも畳み済み)。止まっているのは owner の刺し待ちのみ: 本丸4問(同意止まり/不安混在/相づち固定/端)→ 畳んで判定基準化 → reference/review-genre.md に凍結。経路の gate は木の A-review-impl(akatsuki で刺す / ivy に転記 / AI 仮決め+事後 review)。
- P1 ADE /state の亡霊 handle 掃除 ── /api/ade/state が死んだ tmux の handle を permission のまま残す(bugs/2026-07-10)。修正候補: /state 組み立て時に has-session 突合で dead handle を落とす(runtime.ts:29 tmuxAlive 流用)or last-event 経過で stale drop。どちらが妥当か(正確さ vs コスト vs 長考 worker 誤 drop)未検討。※これは daemon=生きたサービスの改変ゆえ main 直(worker 禁止線)。
- P1 dogfooding-2 の常用化 ── 初回1周は完走(2026-07-09 朝)、idle-trigger 実射で全周も実証(2026-07-10 朝・w4 で bug 記録タスク→adopt→cleanup)。以後、分解できる在庫は既定で ADE 経由に。
- P2 ADE 残在庫(格下げ 2026-07-09)── タブ DnD ゴースト・ports 検出・agent 設定・floating panel 移動。[覗き窓として使って痛みが出たら]※hunk 単位 stage は orca 自体に無い→ won't do 候補。
- P1 専用シェル(localhost ブラウザ)── 方向確定+hotaru は無視して OK(owner)。順序は任された→ ADE の中身の後(そのまま載る)。scope=webview+xterm.js・Tabby 機能移植(workspace タブ/glow/IME fix)・ペイン tear-out。
## Deferred
- 旧様式 view の editorial 移行(decision-ivy-dogfooding / logic-tokens / logic-worker-preamble ── reference/migration.md・一斉変換はしない)。[その view を次に内容ごと焼き直す時]
- watcher の引き継ぎ(残り agentic-engineering/hotaru/consult-cockpit の暫定3本 ── akatsuki は 2026-07-09 夕に実証済み・撤退完了)。[各 repo で自前 session が立った時]
- token 削減の lever 分析と実施。[token 消費ログ(logic-tokens)がたまってから]※畳み係の外注(fold-worker)は won't do(decisions 2026-07-08)── 受動 log の蓄積だけ続ける。
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- xlsx/pdf のページ内表示の磨き(表示自体は実装済)。[実運用で不足が出たら]
