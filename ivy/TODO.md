# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 二重面の収束 ── Q-lv-収束 の刺し待ち(a 殻だけに痩せる / b lavish を fork / c 上流提案 / d 現状維持 / e workbench 一本へ回帰)。判定基準=人が見張る面の数(owner「みる場所が多すぎるのが痛み」2026-07-08=創設則「面は1箇所」の再主張)。
- P1 playbook 型 contextual disclosure(reference/ の必要時開示)── 決着(b) 先行して作る。

## Deferred(lavish 関連)
- 各 repo の view server 再起動で lavish 口を伝播(serve.py は共有・再起動すれば乗る)。[各 repo stream の次セッション]
- Mermaid ノード刺しの opt-in 試行。[図が本当に要る view が出たら]
- live reload の確証(pilot で未確証のまま)。[lavish 経由の畳みで自然に観測できたら決着記録]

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
