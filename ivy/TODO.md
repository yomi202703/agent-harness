# TODO — Ivy

do: 統合ワークベンチ Ivy を建てる。P0・P1 done、dogfooding 中(ivy 自身が既定 repo)。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。

## Active(優先順・queue の木 3巡目で owner 確定)
- P0 fold-worker 化: watcher の起床先を常駐 session から使い捨て headless run(claude -p・sonnet/opus)へ(owner「最優先」)。今日の起床漏れ(bugs/2026-07-07_watcher-wake-silent.md)の恒久解も兼ねる。
- P0 rebake.py を decision view(.stamp なし)にも通す(owner「優先度高め」)。
- P1 ivy 自身の logic 図を焼く(owner「早めに。終わってようやく throughline の上位互換化が可能」)。
- P1 doctrine 反映(owner ratify): file:// / view≠真実 の廃止・anchor-bias 緩和・lavish→Ivy を global CLAUDE.md + throughline/grill-me に。
- P2 repo-shape を磨く(Deferred から昇格・owner「先にやるべきかも」)。
- P2 添付の直し2件: OS D&D で拾えるが box に落とせない / xlsx・pdf 等をダブルクリックで外部アプリ(open)で開く。

## Deferred
- review genre(判定結果一覧・1ページ)の設計 grill。[logic 図完了後に owner が grill を切る(owner「あとで grill 対象に」)]
- xlsx/pdf のページ内表示。[外部アプリで開く運用で不足が出たら(owner「もっと後回し」)]
- bugs/ 全 repo 必須の global 反映。[owner が再開を号令したら]
- 「機構更新=関連ドキュメント同時更新」の規約化の置き場。[owner が置き場を決めたら]
- 別 repo への開放(乾き条件 = Active 完走 + TODO が横断展開以外空)。[乾き条件が満ちたら]
- 他プロジェクトの .lavish→.ivy 改名(別パス): hotaru・lab_akatsuki・agentic-engineering 等6 repo・稼働 server 2つを止めて行う。ivy 本体は両対応で動くので機能上は不要・grep 削減のため。[各 repo の stream が着手 or owner が横断号令]
（済: ivy 単体完結 + grill-me/throughline 抹消 + 6 skill の参照張替 = 2026-07-07 実装。reviewserver は judge-loop の GT 背骨なので削除対象外。詳細 decisions.md）
