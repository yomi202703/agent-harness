# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre ── 器の実装は完了(1号 = akatsuki 判定の review 木を焼き済み・リンク設計の刺しも畳み済み)。止まっているのは owner の刺し待ちのみ: 本丸4問(同意止まり/不安混在/相づち固定/端)→ 畳んで判定基準化 → reference/review-genre.md に凍結。経路の gate は木の A-review-impl(akatsuki で刺す / ivy に転記 / AI 仮決め+事後 review)。
- P1 html-deck 吸収の実装(形c・grill 決着 2026-07-10)── 納品物(deliverable)genre 新設: ①doctrine(reference/deliverable-genre.md ── 6原則の fold+納品フロー: 下書き=刺せる view → export=刺し層/data-* 剥がし+匿名化 gate+検収 → 独立ファイル)②export 機構(scripts)③html-deck の trigger/テンプレ/スクリプト移設・_dev は archive 凍結+ポインタ・skill 抹消。危うい前提 = 納品物に刺し層を焼き込まない事を機械で保証する事(export の検収に含める)。
- P1 dogfooding-2 の常用化 ── 初回1周は完走(2026-07-09 朝)、idle-trigger 実射で全周も実証(2026-07-10 朝・w4 で bug 記録タスク→adopt→cleanup)。以後、分解できる在庫は既定で ADE 経由に。
- P1 専用シェル ── まず Chrome app モードを1日使う(ゼロ実装・owner「a」2026-07-10): `open -na "Google Chrome" --args --app=http://localhost:8090`。Tauri 殻はその痛みを見てから。
- P2 token 削減の lever 分析(Deferred 解除 2026-07-10 owner「そろそろ溜まってきた」)── logic-tokens のログを読み、lever 候補を実測で並べて効く順に提案。
- P2 ADE 残在庫(格下げ 2026-07-09)── タブ DnD ゴースト・ports 検出・agent 設定・floating panel 移動。[覗き窓として使って痛みが出たら]
## Deferred
- bug-hunt harness の live 全周 dogfooding(機構は昼14 で実装・合成 repo で機械オラクル実射まで検収済み)── hunter→repro_gate→反証 verifier→adopt を実 ADE で1本通す。[次の分解可能な実バグ在庫が出た時]
- 旧様式 view の editorial 移行(logic-tokens / logic-worker-preamble / ivy-logic-mermaid-20260708 ── reference/migration.md・一斉変換はしない。mermaid は旧命名の日付付きで、焼き直す時に中身ごと現行名へ。木は token 反映済み・genre 固有様式は維持。ade は 2026-07-10 に logic-ade へ全面焼き直し済み)。[その view を次に内容ごと焼き直す時]
- watcher の引き継ぎ(残り agentic-engineering/consult-cockpit の暫定2本 ── akatsuki は 2026-07-09 夕に実証済み・撤退完了。hotaru は 2026-07-10 に repo ごと削除)。[各 repo で自前 session が立った時]
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]
- xlsx/pdf のページ内表示の磨き(表示自体は実装済)。[実運用で不足が出たら]
