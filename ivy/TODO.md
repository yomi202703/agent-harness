# TODO — Ivy

do: 統合ワークベンチ Ivy。物理 fold 完了(単体完結・旧 skill 抹消)、dogfooding 中。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。
grill 木(.ivy/decision-ivy-dogfooding.html)と常に同期する。TODO の焼き直しにしない ── 各項目に本物の疑問を(reference/grill-genre.md)。

## Active(優先順)
- P0 lavish (c) 折衷の pilot ── 器=(c) で決着(owner「cでやってみるか」2026-07-08)。grill 木の複製1枚で lavish-axi 経由の loop(open→ノード/text-range 刺し→poll→畳み→live reload)を通し、6点(strikes 畳み先・data-src 書き戻し・チャット面・.seen 差分・全 repo 集約・凍結)の生死を実測して grill へ戻す。決着済み8問のうち wake/presence/layout/reload/text-range は lavish 側で自然に満たされる見込み=pilot で確認。床(単体完結)の書き換えは実測後。
- P1 playbook 型 contextual disclosure(reference/ の必要時開示)── 決着(b) 先行して作る。pilot と独立。
- P1 畳んだ刺しの browser 残留再送の修正(bugs/2026-07-08_folded-strike-resent-from-browser-state.md)── lavish 移行で消える面か pilot で判明するまで自前刺し層は現状維持、workbench 側は要修正。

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
