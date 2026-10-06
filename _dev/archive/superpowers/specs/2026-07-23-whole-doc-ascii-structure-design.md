# doc 全体を ASCII 構造にする (design)

date: 2026-07-23
status: proposed

この doc 自体が新形式のドッグフードです。節ごとに `structure` fence を持ち、
罫線は左と上だけで右を閉じません。

## 全体

```structure
▶ 目的 ── スクロール往復をゼロにする
  │
  │ 冒頭ブロック方式は「図を見る」と「本文を読む」で往復が残った
  │ 文が構造の中に居れば往復が消える
  ↓
▶ 決まったこと ── 4 点 + 私が決めた 1 点
  │
  │ 既定 / 範囲 / 罫線 / 手順          § 決まったこと
  │ fence の粒度                       § fence の粒度
  ↓
▶ 規律の差分 ── 何が変わり何が変わらないか
  │
  │ 変わる 3 / 変わらない 4            § 規律の差分
  ↓
▶ 段階 ── P1 から P4
  │
  │ reference 書き直し → CLAUDE.md → dogfood → 記録
  │ └ 途中で形が破綻したら冒頭ブロック方式へ差し戻し   § 退役条件
  ↓
  受け入れ基準 5 項目                   § 受け入れ基準
```

## 目的

```structure
▶ 生まれる、目に見える変化
  │
  │ owner が doc を開いた時、構造を見ることと文を読むことが
  │ 同じ 1 回の視線移動で済む。画面のスクロール往復が消える
  ↓
▶ 冒頭ブロック方式に残っていた欠陥
  │
  │ 図は冒頭、文は下。owner は図で当たりを付けてから下へ飛び、
  │ 文脈を失ってまた図へ戻る。往復そのものがコストだった
  │ └ 2026-07-23 の decisions は往復を許容していた。ここを塞ぐ
  ↓
▶ ASCII を選ぶ理由(HTML との差)
  │
  │ 形の発明にデザインコストがかからない。よって形をケースごとに
  │ AI が選び直せる。規約が形を固定するとこの利益を捨てることになる
  │ 編集も安いので、反復で充実させる運用が成立する
```

## 決まったこと

```structure
  既定    doc 全体が構造。冒頭ブロックだけの形は短い doc の縮退形
  範囲    plan / grill / logic の 3 種のみ
  罫線    左と上だけ。右を閉じない
  手順    骨だけ先に出す → owner 合意 → 本文を埋める
```

範囲について。model-facing の SKILL.md と reference、および台帳
(STATUS / TODO / decisions) は対象外です。台帳は append-only なので
形の統一コストが後から効いてくる。

罫線について。これが CJK 幅問題の実質的な解決です。現行 reference の
「箱の中は ASCII、日本語は凡例へ」は右端に閉じ罫線がある前提の制約でした。
右を開ければ揃える対象が無いので、全角がフォントで 2 倍幅にならなくても
何も崩れません。日本語の本文がそのまま構造の中に入ります。

手順について。ASCII は編集が安いので後から形を直しても回りますが、
形が違ったまま本文を全部書くと捨てる量が最大になります。一番安い時点
(ノードと線だけ) で 1 回だけ止まる形にします。

## fence の粒度

owner の指示ではなく、設計側で決めた 1 点です。

```structure
▶ 採用 ── 節ごとに fence
  │
  │ 節ごとに structure fence。markdown 見出しは fence の外に残す
  │ grep も check_ascii_width.py もそのまま効く
  ↓
  却下 A ── doc 全体を 1 枚の fence   見出しもリンクも死ぬ
  却下 B ── fence 無しの素書き        GitHub 等で行が連結され崩れる
```

## 規律の差分

```structure
▶ 変わる 3
  │
  │ 1  既定が「冒頭にブロック」から「全体が構造」へ
  │ 2  「箱の中は ASCII、日本語は凡例」を「右を閉じない」へ置換
  │ 3  doc 内部の §見出し 参照は不要(ノードが本文を抱えるため)
  ↓
▶ 変わらない 4
  │
  │ 1  主線は縦。横に出るのは本線から外れて終わる枝だけ
  │ 2  4 ノード未満なら散文。ブロックを書かない
  │ 3  表示幅 100 桁。全角 2 桁換算。全角なら約 50 字で行長として妥当
  │ 4  外部参照は file:line。図がソースから drift したら参照が壊れて分かる
```

変わる 3 について。外部参照だけは残します。logic doc が抱える
`file:line` は drift 検知の機能なので、doc 内部参照とは役割が違う。

## 触ってはいけない線

```structure
  第三者パッケージ  ~/.claude/plugins/cache/ の中身を編集しない
  既存の日本語 doc  一括で書き換えない(言語方針の forward-only)
  台帳の過去 entry  2026-07-23 の decisions は書き換えず、新規 1 本を足す
  grill の作法      ## Q 見出しと決着節の分離は変えない
```

## 受け入れ基準

```structure
  1  reference が新形式で書き直され、右を閉じない規律を持つ
  2  CLAUDE.md の Structure before prose 4 行が差し替わり、
     render_harness.py --check が通る
  3  check_ascii_width.py が改修後の全対象 doc で clean
  4  新規に書く plan 1 本が全体構造化されている(この spec が 1 本目)
  5  骨 → 合意 → 本文 の手順が reference に明文化され、
     grill-plan の SKILL.md から参照されている
```

基準 3 について。`check_ascii_width.py` は現行のまま使えます。fence が
節ごとに残るので検査対象の抽出ロジックを変える必要がありません。

## 段階

```structure
▶ P1  reference の書き直し
  │
  │ harness/global/reference/ascii-structure.md を新形式へ
  │ CJK 節を「右を閉じない」へ置換。骨 → 合意 → 本文 を追記
  ↓
▶ P2  CLAUDE.md の差し替え
  │
  │ Structure before prose の 4 行を書き換え
  │ render_harness.py --check で AGENTS.md まで通す
  ↓
▶ P3  skill 配線と dogfood
  │
  │ grill / grill-plan の SKILL.md を新形式の参照へ
  │ check_ascii_width.py を触った doc 全部に当てる
  ↓
▶ P4  記録
  │
  │ docs/decisions/ に 1 本。今日の entry は書き換えず、上書き決定として足す
```

## 退役条件

```structure
▶ 差し戻しの引き金(どちらか)
  │
  │ A  owner が構造を無視して文だけ拾い読みし始める
  │ B  骨の合意ステップが毎回大幅な描き直しになる
  ↓
▶ 差し戻し先
  │
  │ 冒頭ブロックのみの現行形(2026-07-23 の decisions の状態)
  │ └ それでも回らなければ規約自体を撤回し decisions に記録
```

出口を先に書く理由は前回と同じです。ivy の失敗は「誰も使わない常設物」
であり、今回の変更それ自体はその再発を防ぎません。

## 一次情報

```structure
  _dev/archive/decisions/2026-07-23-ascii-structure-blocks.md   上書き対象の決定
  harness/global/reference/ascii-structure.md           改修対象の本体
  harness/global/CLAUDE.md § Structure before prose     常駐 4 行
  scripts/check_ascii_width.py                          幅の機械検査
  _dev/plan/ascii-structure-blocks.md                   前回の design
  owner の WAIS-IV (PRI 130 / VCI 108 / PSI 98)         空間優位の根拠
```
