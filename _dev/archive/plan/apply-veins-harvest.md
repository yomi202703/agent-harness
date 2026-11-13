# veins の収穫を自分の環境に適用 実装計画

grill: `_dev/archive/grill/apply-veins-harvest.md`(2026-07-18 決着)。

## 目的

veins が拾った設計機構のうち、doc/原則の修正で完結する3件を自分の環境に入れる: (3) global CLAUDE.md を progressive disclosure で薄くする(ETH Zurich の実測=常時注入の条件付き詳細が出力を劣化させ +20% コスト)、(1) model-arbitrated-permissions の原則を明文化、(4) worktree 使い捨て規律の明文化。(2) context 前払いは新機構なので別 grill に分離。

## 触ってはいけない線

- ガバナンス doctrine の本体(四役の役割定義・do-it-yourself の model-pin 規則・言語方針の芯・session start 手順)は失わない。移すだけで、消さない。
- 過去 decisions は書き換えない。
- global CLAUDE.md は ~/.claude/CLAUDE.md への symlink 元(harness/global/CLAUDE.md)。source を直す。~/.claude 側は触らない。
- 移した参照 doc は「そのトピックが関係する時だけ読む」もの。常時注入に戻さない(progressive disclosure の趣旨)。
- harnessctl.py の他 surface のレンダリングを壊さない。

## 受け入れ基準

- global CLAUDE.md が 1950 words から 800語台に減り、かつ四役・言語方針・do-it-yourself の model-pin・session start・出力様式は全て(本体か1行ポインタ経由で)辿れる。
- 移した各節(handoff pickup / ivy 詳細 / LLM executor 向け prompt 作法 / 並行編集作法 / doc governance の深部)が harness/global/reference/ に無損失で存在し、global から1行で指されている。
- orchestrate SKILL.md に worktree 使い捨て規律の一行、orchestrate か yolo に model-arbitrated 承認の原則一行が入っている。
- `python3 scripts/harnessctl.py`(または該当の status/verify)が global surface を壊さず通る。symlink 経由で ~/.claude/CLAUDE.md が新 global を映す。

## 段階1: global CLAUDE.md の節を「芯 / 条件付き」に仕分ける

すること:
- harness/global/CLAUDE.md を読み、節ごとに常時注入すべき芯か特定状況専用かを判定する。
  - 芯(残す・必要なら圧縮): 出力様式、言語方針、documentation governance の四役の役割と主要規則、session start、do-it-yourself の model-pin と「委譲は /orchestrate 経由」。
  - 条件付き(参照へ移す): handoff pickup(foundation.md を渡された時だけ)、ivy view 層の詳細(.ivy がある repo だけ・既に「full method は ivy skill」と言っている)、writing prompts for LLM executors(judge/extractor prompt を書く時だけ)、parallel sessions on ~/.claude(~/.claude を編集する時だけ)、doc governance の深部詳細(bugs/sources の細則)。
- 確かめ方: 仕分け表が全節を覆っている(取りこぼしゼロ)。

うまくいかない時の代替: 芯か条件付きか迷う節は芯に倒す(過剰に残す方が安全・doctrine を落とすより良い)。

## 段階2: 参照 doc を作り、条件付き節を無損失で移す

すること:
- harness/global/reference/ を作り、条件付き各節を1ファイルに移す(handoff-pickup.md / ivy-view-layer.md / llm-executor-prompts.md / parallel-claude-sessions.md / doc-governance-detail.md)。本文はそのまま(要約でなく移設)。
- 確かめ方: 移設前後で条件付き節の本文が byte 単位で残っている(diff で確認)。

うまくいかない時の代替: 既存 skill が同内容を持つ節(ivy)は、参照 doc を作らず既存 skill を指してよい。二重管理を避ける。

## 段階3: global CLAUDE.md を芯 + 1行ポインタに書き換える

すること:
- 芯の節は残し(冗長な言い換えは圧縮)、条件付き節は「<トピック>が関係する時は harness/global/reference/<file> を読む」の1行ポインタに置換。
- 確かめ方: word count 800語台。ポインタが全移設先を指す。~/.claude/CLAUDE.md(symlink)が新内容を映す。

うまくいかない時の代替: 800語に届かない場合、芯の圧縮を進めるが doctrine は落とさない(語数は目標であって上限ではない・落とすくらいなら残す)。

## 段階4: (1)(4) の原則明文化

すること:
- orchestrate SKILL.md の worktree 節に一行: approach が外れたら branch でなく worktree を捨てる(native worktree は未変更なら自動回収)。
- orchestrate SKILL.md(reviewer 裁定の近く)か yolo SKILL.md に一行: 承認判断は静的な人へのプロンプトでなく文脈を読むモデル裁定に寄せる、が既存挙動(fresh reviewer 裁定 / git-revertable ルール)の背後原則。
- 確かめ方: 両 skill に一行ずつ入り、既存文と矛盾しない。

うまくいかない時の代替: なし(doc 一行)。

## 段階5: 検証・記録・別 grill 分離

すること:
- harnessctl の status/verify を回し global surface が壊れないこと、symlink 経由の反映を確認。
- decisions に4件の適用結果(何を移し何を残したか、(2) を別 grill に分けた判断)を記録。
- (2) context 前払いを新規 grill 種として TODO へ(独立 grill: 生成単位・生成者・置き場・注入方法を詰める)。
- 確かめ方: 受け入れ基準を全項目目視確認。

うまくいかない時の代替: harnessctl が global の変更で警告を出す場合、レンダリング前提(machine_context)を確認し、CLAUDE.md は素の md なのでテンプレ変数を新設しない(既存の素通し配線のまま)。
