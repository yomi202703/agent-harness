# Current status

- Grillはmainが少数の問いを詰め、決着した問い木から実装planを作る。
- liveな問い木は `_dev/grill/`、settled planは `_dev/plan/`、判断履歴は `_dev/decisions.md` に置く。
- 2026-07-18: 「質問回数が少なくて不安」に4点セットを実装済み(reference/forge.md 全面 + SKILL.md 作法2行)。検出ゲート(帰結が変わる読みが2つ以上で問う)/ 具体実例化 / 無条件の見落とし点検 / 読み合わせ(確信した芯の訂正窓)/ 問い数=完了条件の出力。根拠は永続 vault `~/superdeepresearch/question-forging/`(一次20+実装2、反証+kill-review 済み)。決着木は archive へ。SKILL.md/forge.md は tracked ゆえ未 commit(owner の commit 待ち)。
- 監視: 読み合わせが常に無訂正なら外す等、falsifier は次の実走で測る(decisions 2026-07-18 参照)。
- plan compilerは手動運用で、次の実装系dogfoodを入力fixtureとして待っている。
