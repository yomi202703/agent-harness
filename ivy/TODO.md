# TODO — Ivy

do: 統合ワークベンチ Ivy を建てる。P0・P1 done、dogfooding 中(ivy 自身が既定 repo)。
output path: 器の実装 = ivy/templates/ + ivy/.ivy/。決定は _dev/decisions.md、設計は _dev/architecture.md。

## Active(= queue の木 .ivy/decision-ivy-dogfooding.html の青と1:1・回答待ち)
- P2' doctrine 反映(owner ratify): file:// / view≠真実 の廃止・anchor-bias 緩和・lavish→Ivy を global CLAUDE.md + throughline/grill-me に。
- P2' アプリ内 skill 実行・prompts 編集・xlsx/pdf native・鮮度の再設計(順番は木の O-P2束の順番で決める)。
- P2'' rebake.py を decision view(.stamp なし)にも通す(現状は logic view 前提 ── decision の刺し層同期は畳み時の直接置換)。
- genre の残り: ivy 自身の logic 図(throughline)・review genre の第一歩・不足機能の洗い出し(木の同名 root で回答待ち)。
- fold-worker 化: watcher の起床先を常駐 session から使い捨て headless run(claude -p・sonnet/opus)へ ── token 浪費の根治(_dev/decisions.md 2026-07-07 反省会)。

## Deferred
- bugs/ 全 repo 必須の global 反映(owner「まだ考える必要ない後回し案件。todoに溜めて」)。[owner が再開を号令したら]
- 「機構更新=関連ドキュメント同時更新」の規約化の置き場(owner「todoとして残して」。実務は commit 規約で回っている)。[owner が置き場を決めたら]
- repo-shape を磨く(owner「今後磨きたいが今は todo で OK」)。[owner が号令したら]
- 別 repo への開放(乾き条件 = dogfooding grill 完走 + TODO が横断展開以外空)。[乾き条件が満ちたら]
- 物理 fold + SKILL.md 整形(方向確定 2026-07-07・decisions.md): grill-me を ivy へ吸収 ── 機構(briefing.html/serve.py の重複)は畳んで捨て・方法論は ivy の decision genre doctrine へ。ivy/throughline/grill-me の肥大 SKILL.md を ai-wiki 型(薄い root + `reference/` 分岐)に /skill-shape で整形。実行詳細 = L1 strike-layer 所有権 / 第三 repo の serve。[着手は現 Active 消化後・doctrine 反映と同時に整合]
