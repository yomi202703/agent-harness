# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 lavish-axi 取り込み ── 個別8問は刺しで決着(2026-07-08): wake=long-poll 置換 / presence・layout 監査=lavish 同型(poll 上に載る) / text-range=key 拡張 / live reload=導入 / playbook 開示=先行して作る / mermaid=図が要る view で opt-in 試行 / export=見送り。実装着手は器の1問(Q-lv-器: 自前 templates 維持 or lavish-axi 依存 or 折衷)の刺し待ち ── 答えで全実装の形が変わる。
- P0 畳んだ刺しの browser 残留再送の修正(bugs/2026-07-08_folded-strike-resent-from-browser-state.md)── 送信成功時に note 欄を空にする等。lavish 取り込みの刺し層改修と同時に潰す。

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
