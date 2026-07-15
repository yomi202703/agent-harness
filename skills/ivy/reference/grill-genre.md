# grill genre — 撤去済み(pointer)

grill(作る前に何を決めるかを鍛造する)は 2026-07-14 に ivy の html genre から外し、独立 skill `skills/grill/` へ一本化した(ADR: grill _dev/decisions.md 2026-07-13「grill を独立 skill へ戻す+出力を md 化」/ ivy _dev/decisions.md 2026-07-14「html grill genre 完全撤去」)。

- grill の出力は md ── 問い木 = `<repo>/_dev/grill/<topic>.md`、plan = `<repo>/_dev/plan/<topic>.md`。owner は ivy の IDE(サイドバー・HOME 全体編集)で直接開いて刺す/編集する。strike-layer の html poll ループは経由しない。
- ivy の「実行キューの木」も md へ ── 真実は `<repo>/_dev/TODO.md`、深掘りは `_dev/grill/`。旧 live view(decision-ivy-dogfooding.html)は `narrative/2026-07-14_decision-ivy-dogfooding.html` に凍結。
- html の問い木テンプレ(旧 briefing.html)は削除済み。ivy に残る html genre は logic と review のみ。

## review が引き継ぐ「問い木の作法」(review-genre.md 凍結まで暫定でここに残す)

review genre は今も html の問い木で、判定の傾向を gate 化してノードに載せる。その作法は grill 由来の型をそのまま使う:

- gate 先行 ── 「これは何を生むか(観測可能な変化1文)」「今ほんとうに必要か(drop/defer/もっと小さく)」「最も危うい前提は・安く試せるか」「blocker は症状か原因か」を木の根に置く。
- 網羅 ── 全枝を一度に外部化。各問いは生まれた元の答えを ← で名指す。review は判定の1件を settle まで木に載せ、settle→narrative 凍結(下)で丸ごと archival する ── だから live な間は答えを引用して残す(review 固有の archival 経路)。※ grill md(独立 skill・plan の土台)は逆で、決着は簡潔に残し棄却/陳腐化は消して理由を decisions へ送る(grill SKILL.md の作法)── review の「凍結で残す」と grill md の「clean に保つ」を混同しない。
- 推し禁止 ── ページでも chat でも推奨を出さない(遅い同意へ誘導する)。事実は事実として述べ、見解は明示的に問われた時だけ。
- settle ── 開いた問いが無く終端の判断が下ったら narrative/ へ凍結(data-strikes を剥がす)。

配信・刺し・畳みの仕組みは reference/poll-mechanism.md、様式は reference/design.md。この節は review genre の doctrine を `reference/review-genre.md` に凍結する時(TODO P0)に移し、本 doc は純 pointer にする。
