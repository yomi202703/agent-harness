# grill pointer

作る前の問い詰めと実装計画は独立 skill `skills/grill/` が所有する。

- 問い木: `<repo>/_dev/grill/<topic>.md`
- plan: `<repo>/_dev/plan/<topic>.md`
- 実行キュー: `<repo>/_dev/TODO.md`
- owner は Ivy の IDE から md を直接開いて編集する。
- Ivy の html genre は logic と review。

## review が引き継ぐ「問い木の作法」(review-genre.md 凍結まで暫定でここに残す)

review genre は今も html の問い木で、判定の傾向を gate 化してノードに載せる。その作法は grill 由来の型をそのまま使う:

- gate 先行 ── 「これは何を生むか(観測可能な変化1文)」「今ほんとうに必要か(drop/defer/もっと小さく)」「最も危うい前提は・安く試せるか」「blocker は症状か原因か」を木の根に置く。
- 網羅 ── 全枝を一度に外部化。各問いは生まれた元の答えを ← で名指す。review は判定の1件を settle まで木に載せ、settle→narrative 凍結(下)で丸ごと archival する ── だから live な間は答えを引用して残す(review 固有の archival 経路)。※ grill md(独立 skill・plan の土台)は逆で、決着は簡潔に残し棄却/陳腐化は消して理由を decisions へ送る(grill SKILL.md の作法)── review の「凍結で残す」と grill md の「clean に保つ」を混同しない。
- 判定材料と推奨を区別して書く。推奨には根拠を添え、人が最終判断する。
- settle ── 開いた問いが無く終端の判断が下ったら narrative/ へ凍結(data-strikes を剥がす)。

配信・刺し・畳みは reference/strike-mechanism.md、様式は reference/design.md を参照する。
