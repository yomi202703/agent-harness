# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre 実装 ── owner 設計確定(2026-07-08・Q-review-genre): 判定理由の類似でグルーピング(○×でなく「同じ禁止文言」「同じ抽出対象」)・完全自由記述を主(verdict ボタンは従)・diff と描画結果の並置。位置づけ=「grill で要件固め→yolo 1時間→logic/review で確認」の受け皿。
- P1 複数セッション/複数 repo ── owner 解禁(2026-07-08)。残り=同一 repo 複数 session の strikes 競合・複数 workbench のポート規約。設計から。
- P1 fold-worker 化 ── owner「実装計画に含めて OK」(2026-07-08)。第一歩=保留4疑問(cold 畳みの正しさ・cache 失効が支配項か・最小セット境界・二重畳みロック)の設計。
- P2 許可待ちクイックキーの実運用検証 ── ↵/1/2/3/esc を実際の trust/permission 画面で当てて過不足を見る(実装済み・実戦未)。

## Deferred(lavish/ADE 関連)
- 各 repo の view server 再起動で新口(term/agents/chatclear)を伝播(serve.py は共有・再起動すれば乗る)。[各 repo stream の次セッション]
- Mermaid ノード刺しの opt-in 試行。[図が本当に要る view が出たら]
- worktree 隔離 agent の merge/cleanup 動線の磨き(spawn→compare→merge/cleanup は e2e 済・実運用未)。[並列 agent を実運用し始めたら]
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]

## Deferred
- token 削減の lever 分析と実施。[token 消費ログ(logic-tokens)がたまってから]
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- xlsx/pdf のページ内表示の磨き(表示自体は v2/v3 で実装済)。[実運用で不足が出たら]
- bugs/ 全 repo 必須の global 反映。[owner 号令]
- 「機構更新=関連ドキュメント同時更新」の規約の置き場。[owner が置き場を決める]
- 別 repo への開放。[Active 完走 + TODO が横断展開以外空]
- 他プロジェクトの .lavish→.ivy 一斉改名。[各 repo の stream が着手 or owner 横断号令]
