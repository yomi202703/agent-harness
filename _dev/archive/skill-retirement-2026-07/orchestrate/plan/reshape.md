# orchestrate 再設計: yolo 分離 + Iron Law 緩和

出典: `_dev/archive/grill/reshape.md`(2026-07-17 決着)。

## 目的

- 「yolo / 雑にいい感じに進めて」で5体パイプラインが立つ誤発火を止め、その受け皿として薄い /yolo skill を新設する。
- orchestrate 本体の Iron Law を DESIGN-OPINIONS の信条「委譲は breadth にだけ使う」に揃えて緩め、遅さの主因(単独・逐次 task の強制委譲)を取り除く。

## 触ってはいけない線

- `~/.claude/agents/implementer.md` は変えない(worktree なし枝の実行体として存続)。
- global CLAUDE.md の「Execution delegation goes through /orchestrate」行は変えない(委譲の入口という事実は変わらない)。
- orchestrate `_dev/decisions.md` の過去エントリは書き換えない(追記のみ)。
- dispatch contract の返り形式(STATUS/CHANGED/...)は変えない(既存 worker 運用との互換)。

## 受け入れ基準(目に見える形で)

- orchestrate SKILL.md の description に「yolo」が含まれない。
- `~/.claude/skills/yolo/SKILL.md` が存在し、次 session の skill 一覧に出る。
- orchestrate SKILL.md に「並列化できなくても委譲できる」「単独 task も worker に渡す」の条文が無く、委譲基準が「breadth / 並列が効く / 出力がうるさい」になっている。
- 変更一式が ~/.claude に小さく commit されている。

## 段階

### 1. /yolo skill 新設

- すること: `~/.claude/skills/yolo/SKILL.md` を十数行で書く。中身: (a) 発火語 = yolo・雑に進めて・いい感じに最後まで・確認なしで走って、(b) 意味論 = 合意済みゴール/計画を確認なしで最後まで走る・main が自分で実装してよい(委譲義務なし)・止まるのは元に戻せない操作と計画の穴だけ(grill の「元に戻せるなら止まらない」規則を参照)、(c) 終端 = 終わったら e2e で動きを確かめ(/verify 相当)、結果を忠実報告(失敗は失敗と書く)。
- 確かめ方: ファイルが存在し、description に発火語が入っている。行数が肥大していない(目安 20 行以内)。
- うまくいかない時の代替: 書いてみて「素の継続実行と差分が無い」と判明したら、skill を捨てて Q1 案A(trigger 削除のみ)に落とし、その判断を decisions に記録する。

### 2. orchestrate SKILL.md の簡略化

- すること:
  - description から yolo の一文を削除し、発火条件を「名指し(並列で・オーケストレーションして・subagent に任せて)+ 独立 task が複数あって並列が効く時」に絞る。
  - Iron Law から「並列化できなくても委譲できる」「単独 task も一人の worker に渡す」を削除。委譲基準を「breadth(fan-out 調査)・並列が効く実装・出力がうるさく main context を汚す作業」に書き換える。逐次・単独 task は main が直接やってよい旨を明記。
  - review loop を重さ比例にする: worker の設計判断を含む write task は fresh reviewer 必須のまま、機械的(仕様完全指定)task は main の diff 検算だけで受入可。
- 確かめ方: 受け入れ基準の grep(旧条文が無い・新基準がある)。DESIGN-OPINIONS「委譲と判断」節と読み比べて矛盾が無い。
- うまくいかない時の代替: 条文削除で他節(Blocked routing・Continuous execution)と辻褄が合わなくなったら、行単位の削除でなくその節ごと書き直す。Continuous execution 節の中身が /yolo と重複したら、orchestrate 側は「承認済み計画を task graph の入口にする」だけ残して薄くする。

### 3. 台帳と片づけ

- すること: orchestrate `_dev/decisions.md` に日付つきエントリを追記(yolo 分離の理由・Iron Law 緩和の理由・DESIGN-OPINIONS との整合)。grill 問い木は archive へ移動済みであることを確認。~/.claude で pull/rebase してから小さく commit(他 session の WIP hunk は混ぜない)。
- 確かめ方: git log に commit が見える。`_dev/grill/` に進行中の木が残っていない。
- うまくいかない時の代替: 他 session の未 commit 変更が同じファイルにあれば、自分の hunk だけ stage して commit する(global CLAUDE.md の並行 session 規則)。
