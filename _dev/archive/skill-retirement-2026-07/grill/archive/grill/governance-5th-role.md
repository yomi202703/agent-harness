# grill: grill/ を governance の durable な役として立てるか(settled: defer)

対象: 「grill/ フォルダを four-role governance の durable な役(plan 台帳)として立てる」大改修。

## 決着(2026-07-14 defer)
- 根 gate(G1/G2/G5)を owner に通した結果、durable な役へは昇格しない ── 最小形(現行の `_dev/plan/<topic>.md` を置くだけ・「役」とは呼ばない)で dogfooding を先に測る。
- gate 作法「正直な答えが drop/defer/もっと小さくならそこで止める」に従い、枝A-G(役の境界/plan↔TODO 二重ソース/陳腐化/repo-shape 波及/順序と受入基準/ivy 固有/失敗分岐)はすべて「役へ昇格する」前提の問いゆえ短絡。build に転じた時に再度開く。
- unblock trigger: dogfooding で「plain plan/ md では足りない」と実測で出た時。その時に初めて役への昇格 + 実装 plan の compile を検討。
- 詳細は _dev/decisions.md 2026-07-14「grill/ を durable な役に昇格しない」。

## 開いていた根 gate(参照 ── build 転換時に再オープン)
- G1 観測可能な変化: plan/ に md を置くのと比べ「役に昇格」は何を変えるか。
- G2 今必要か: (a)役宣言なしで grill/ md 1本、(b)plan を decisions/narrative へ、(c)plan/ だけ足して役と呼ばない ── どれで足りないか。
- G3 症状か原因か: 真因が TODO の投影化なら役追加は症状治療では。
- G4 自分の gate 作法に通したか。
- G5 可逆性: doctrine と全 repo repo-shape に焼いた後の巻き戻し費用。最小形で先に測るのが妥当では ← この gate が defer を導いた。
