# gleaning-resolution

P4 ingest の中核。単発抽出はカバレッジを落とす。gleaning で言及手法の網羅を上げ、entity resolution で重複ノードを避ける。

## gleaning
source を書いたら1-2回追い抽出する。「この資料が名指しする手法・システム・命名技法を全部挙げよ。前回の抽出で見落としたものは」。特に比較したベースライン、related work の名指し、ablation の変種名、基づく/上回る/反証する対象。落とし物を `## 関連手法` 節に横リンクで張り、比較対象/基づく/上位互換/反証 を1語添える。GraphRAG の gleaning(missed entities を add する YES/NO ループ)の手作業版。

## entity resolution
言及を統制語彙(既存ノード)に寄せてから張る。既存ノードに一致(method slug か source 通称)ならそのノードへリンク。一致しないが複数資料(3本以上)が名指しするなら `methods/<slug>`(status: baseline)を新設して辺を落とす。単発言及は本文テキストのまま置きノード化しない。統制語彙(既存ノード一覧)を fan-out 前に固定し nodemap として subagent に渡す。同一実体を別 slug で2ノード作らない(それを怠ると幻覚を構造化する)。

## 集約
同一 entity が複数資料から言及される時、その method ノードは全言及を統合した記述にする。1ノードが全引用を束ねる。

## fan-out
大量規模は sonnet subagent をバッチ並列にする。各 subagent に nodemap と raw/source と gleaning 規律を渡す。main が diff を読んで adopt する。verdict と supersession の判断は main、抽出は sonnet。
