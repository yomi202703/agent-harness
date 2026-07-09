# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre ── 器の実装は完了(1号 = akatsuki 判定の review 木を焼き済み・リンク設計の刺しも畳み済み)。止まっているのは owner の刺し待ちのみ: 本丸4問(同意止まり/不安混在/相づち固定/端)→ 畳んで判定基準化 → reference/review-genre.md に凍結。経路の gate は木の A-review-impl(akatsuki で刺す / ivy に転記 / AI 仮決め+事後 review)。
- P0 gate→grill bridge の実戦1周(v1 実装済み 2026-07-09 未明・decisions 参照: ask→即 gate 化→木に live 節→resolve で消える、をダミーで実証済み)── 残り = 本物の worker で1周(main が配る→worker が詰まって ask→owner が木で刺す→main が畳んで resolve→完走→回収)。他 repo の view(cross-origin)対応は保留。
- P1 dogfooding-2 ── main(私)が ADE を実行プールとして常用: 分解できる在庫を daemon API 直で配り、diff 現物読み→採用/棄却。bridge の実戦検証を兼ねる。
- P2 ADE 残在庫(格下げ 2026-07-09)── タブ DnD ゴースト・ports 検出・agent 設定・floating panel 移動。[覗き窓として使って痛みが出たら]※hunk 単位 stage は orca 自体に無い→ won't do 候補。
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
