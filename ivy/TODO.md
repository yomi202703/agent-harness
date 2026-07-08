# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 (済→追認待ち) v3 = lavish chrome 移植(gen=5)・orca fan-out(orchestrate/compare/merge/cleanup)・xlsx 原型維持・拡張子全対応。実ブラウザ e2e 済み。開いた問い: Q-v3-rightpane(右ペインで chrome が窮屈)・Q-review-genre。
- P0 (済→報告待ち) owner の朝の追認 ── 夜間 yolo v2 で ivy を lavish/orca/ivy 代替の ADE web app にした(Agents 節 spawn/steer/kill・状態3層検出・agent diff・端末タブ・刺し層 gen=4〔text-range/layout 監査/live reload〕・xlsx/pdf/csv・token 台帳・genre チップ)。1日 dogfood して痛み(見る場所の多さ)が消えたか体で判定。削る/直す枝は木に刺し1つ。
- P1 presence 表示の重複 ── workbench header の presence チップ(watcher/lavish)と view 内 Conversation の presence バナーが二重。lavish:… は gen=5 自前化で不要。header チップの lavish 部と旧 lavish ボタンを撤去するか要検討。
- P1 claude agent の trust/permission を面から答える動線 ── 現状は端末タブか steer 欄で人が答える(自動承認は self-mod ガードで不採用)。「許可待ち」検出は動く。面のボタン化は要検討。

## Deferred(lavish/ADE 関連)
- 各 repo の view server 再起動で新口(lavish/term/agents)を伝播(serve.py は共有・再起動すれば乗る)。[各 repo stream の次セッション]
- Mermaid ノード刺しの opt-in 試行。[図が本当に要る view が出たら]
- worktree 隔離 agent の merge/cleanup 動線(現状 spawn のみ・回収は手動)。[並列 agent を実運用し始めたら]
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]

## Deferred
- token 削減の lever 分析と実施(fold-worker 含む具体策の選定)。[token 消費ログ(logic-tokens)がたまってから]
- fold-worker 化(常駐→使い捨て worker)。[log がたまり lever 分析で必要と出たら / owner 号令]
- 複数セッション/複数 repo(ポートと poll の分離)。[1 workbench 1 port で不足が出たら]
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- review genre(判定結果一覧・1ページ)の設計 grill。[logic 図完了後に owner が切る]
- xlsx/pdf のページ内表示。[外部アプリ運用で不足が出たら]
- bugs/ 全 repo 必須の global 反映。[owner 号令]
- 「機構更新=関連ドキュメント同時更新」の規約の置き場。[owner が置き場を決める]
- 別 repo への開放。[Active 完走 + TODO が横断展開以外空]
- 他プロジェクトの .lavish→.ivy 一斉改名。[各 repo の stream が着手 or owner 横断号令]
