# TODO — Ivy

do: 統合ワークベンチ Ivy を建てる。P0(poll/server 堅牢化)は done。次は P1(thin-slice app)。
output path: 器の実装 = ivy/(コード置き場は P1 で決める)。決定は _dev/decisions.md、設計は _dev/architecture.md。

## Active
(なし ── P1 着手の号令待ち)

## Deferred
- P1 thin-slice app(IDE 3領域・md/html/code 描画・genre = logic/decision/review/editor/prompts・pdf/xlsx は外部開くボタン・画像 D&D)。[owner が P1 着手を号令したら]
- 物理移行(任意・重い): throughline/grill-me のコード移設 + `.lavish→.ivy` 改名。当面は wiring で見送り ── 名指し合成が広範に壊れるため合成モデルの再設計を伴う(_dev/decisions.md「配線を採用」)。app の前提ではない。[owner が物理統合を号令し、専用 grill を切ったら]
- P2 アプリ内 skill 実行・prompts 編集・xlsx/pdf native・鮮度の再設計。[P1 が done になったら]
- P2 file:// / view≠真実 の廃止を global CLAUDE.md + throughline/grill-me doctrine に反映。[P1 が done になったら]
- P2 anchor-bias 緩和(推しを出してよい)を grill-me/global に反映。[P1 が done になったら]
- 第三者ツール lavish-axi の採否(再利用 lean は「ある程度 OK」)。[P1 実装設計に入ったら]
