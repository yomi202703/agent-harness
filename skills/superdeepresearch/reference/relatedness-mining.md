# relatedness-mining

wiki を読み、既にあるエッジ/クラスタの関連性から新クエリを起こす。wiki は結果を落とす sink であると同時にクエリ着想の source になる。P0 で毎回通す。gap-fuel(欠け)とは別種の、既存の繋がりから起こす生成的な燃料。

## 4パターン
- bridge/analogy: 別 family のノードが同じ機構や性質を共有している所を探す。越境で束ねられるノード群があれば「他に越境で移せる donor 機構は」を起こす。分野をまたぐ類推が最も強い着想源。
- dense-cluster adjacency: よく埋まったクラスタの隣接未探索サブトピックを起こす。「この系統は厚いが角度 X から見ていない」。
- shared-baseline lineage: 同じ baseline ノードを共有する source 群の系譜を辿り、共通の親や対抗を検索標的にする。引用データがあるなら `cite_graph.py`(reference/citation-graph.md)がこの共有 baseline を機械で直接与える(external in-degree 上位 = 皆が引く共通の親)。
- concept-pair combination: まだリンクされていない concept 対を選び「その組合せは存在するか」を検索する。既存の掛け算で未踏の交差を探す。

## 出し方
main か opus subagent が index と concepts と methods を読み、4パターンで候補クエリを列挙する。ここでも ideas/ は読まない(答案漏洩防止)。候補を frontier に足し、P1 でクエリ化する。
