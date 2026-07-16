# freshness-ledger

収束は常に「日付 X 時点」でしかない。ノードに鮮度を持たせ、TTL 超過で frontier へ再投入する。snapshot は腐る。

## 持ち方
各ノードの frontmatter に `last_searched: YYYY-MM-DD`(そのノードを最後に検索した日)と `refresh_ttl: <N>d`(再検索までの日数)を持たせる。

## 判定
`scripts/gaps.py --vault <v> [--today YYYY-MM-DD]` が last_searched + refresh_ttl <= today のノードを stale として frontier に出す。stale は「その topic の新着を鮮度軸で再検索」に変換する(frontier-derivation)。

## TTL の当て方
動きの速い領域(production 系・SOTA が月次で動く)は短い TTL。基礎/古典/在圏外で確定した族は長い TTL。収束宣言したノードにも TTL を付ける。TTL 無限は staleness を設計に入れることで、モデル cutoff の失敗の再現になる。
