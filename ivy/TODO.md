# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 review genre 実装 ── 形式決着(owner 2026-07-08): grill と同形。agent が判定結果から傾向を切り出し「この傾向にどう対応するか?」の問いにして木に載せ、判定の現物を証拠としてぶら下げる。束ねテンプレは作らない(案件ごと)。次=最初の実物(lab_akatsuki の判定)で1枚焼いて実証。
- P1 複数 repo 並行の実証 ── 器は充足済み(repo ごと server+:8090 集約+view ごと会話)。lab_akatsuki の server 立て直し+watcher 運用で通しの実証(server 伝播の Deferred を吸収)。同一 repo は 1 session 原則(排他は作らない・owner 2026-07-08)。
- P2 Mermaid ノード刺しの opt-in 試行 ── owner 昇格(2026-07-08)。最初の実物を選んで1枚・vendor の床判断込み。
- P2 worktree 隔離 agent の merge/cleanup 動線の磨き ── owner 昇格(同)。本物のタスクで fan-out を1回実運用して痛みを拾う。

## Deferred
- token 削減の lever 分析と実施。[token 消費ログ(logic-tokens)がたまってから]※畳み係の外注(fold-worker)は won't do(decisions 2026-07-08)── 受動 log の蓄積だけ続ける。
- overlapping-text 監査(gen=4 は overflow/clipped のみ)。[誤検出許容度が要る場面が出たら]
- ペインに genre 表示を足す。[grill ラベル撤去後にどの資料か分からなくなったら]
- xlsx/pdf のページ内表示の磨き(表示自体は実装済)。[実運用で不足が出たら]
- bugs/ 全 repo 必須の global 反映。[owner 号令]
- 「機構更新=関連ドキュメント同時更新」の規約の置き場。[owner が置き場を決める]
- 別 repo への開放。[Active 完走 + TODO が横断展開以外空]
- 他プロジェクトの .lavish→.ivy 一斉改名。[各 repo の stream が着手 or owner 横断号令]
