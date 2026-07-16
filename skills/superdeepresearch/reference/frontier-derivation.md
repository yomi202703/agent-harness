# frontier-derivation

frontier は次に検索する物のリスト。AI の想像でなく機械と wiki から出す。

## gap 種別からクエリへ
`scripts/gaps.py --vault <v>` が JSON で出す gap を検索クエリに変換する。

- orphans(inbound 0): そのノードが何と繋がるかを検索する(「X 関連手法」「X が比較される先」)。
- single_inbound(method/source が1本しか張られていない): 取りこぼした関連を gleaning で拾う検索。
- sources_missing_verdict: 一次を取り直して verdict を確定する検索(P3 verify へ直行)。
- stale(TTL 超過): その topic の新着を鮮度軸で再検索する。
- assumption_risk(弱 grounding × load-bearing): 明示的に弱い grounding(abstract 等)なのに多くが依存する source。一次を取り直して grounding を上げる(P3 verify 直行)。framing risk の機械信号。
- missing_grounding(inbound 高いのに grounding 未設定): grounding を明記する backfill。provenance を揃えて assumption-audit を効かせる下地。
- unrefuted_load_bearing(inbound≥2 なのに `refute` 記録が無い): 依存されるのに反証パスを通していない source。反証 sweep(P3 adversarial + per-claim 裏取り)に回し、生き残ったら `refute: survived` を記録する。昇格ゲート(promotion-gate.md)の機械信号。context/reference/在圏外 は load-bearing でないので対象外。

citation-frontier は別 script(`cite_graph.py analyze`)から来る。`missing_refs_frontier`(corpus の複数資料が引くのに未収録の資料)を external in-degree 順に ingest 候補にする。gap-fuel が vault 内部の欠けなのに対し、これは引用データが指す外部の欠け。substrate(topic のレバーでない汎用基盤)は人が外す。詳細 reference/citation-graph.md。

## クエリの軸
各 gap を2軸に割る(deep-strict と同じ): 鮮度軸(日付つき・最新)と canonical 軸(日付なし・基礎/標準/baseline)。relatedness で見えた連結は「その連結が本当に存在するか」の検証クエリにする。donor はその領域の機構名で叩く。

## 打ち切りと持ち越し
1サイクルの検索予算で frontier を上位から処理する。残りは消さず次サイクルへ持ち越す。frontier は減っても relatedness と donor と freshness が補充するので枯れない。
