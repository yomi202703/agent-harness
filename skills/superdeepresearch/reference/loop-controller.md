# loop-controller

1サイクルを P0→P5 の固定順で回す。P5 の completeness critic の出力が次サイクル P0 の frontier になる。

## 回し方
1サイクルは1 context で回す。長期運用は loop skill で interval 起動するか CronCreate で periodic refresh する。各サイクル頭で `scripts/gaps.py --vault <v>` と relatedness-mining で frontier を作る。frontier は1サイクルの検索予算でサイズを打ち切ってよい。打ち切った分は消えず次サイクルに残る。

## yield-aware 配分
検索予算は生成源に均等割りしない。gaps.py の `yield_by_via`(生成源別の生き残り = verdict 確定・load-bearing 化)を見て高収率の生成源へ寄せる。ただし各生成源に floor を置きゼロにしない(freshness/donor を切ると echo chamber 化する)。支配クラスタの内部自己引用密度が高い(citation-graph)ときは飽和信号で、exogenous(donor/実装/別分野)かつ disconfirming(反証/citation-gap)側へ寄せる。配分は topic ごとに測り直す(SKILL の yield-aware 節)。ingest 時に各 source へ `via:` を付け、この測定を成立させる。

## 停止規則
停止は frontier 空かつ donor キュー空かつ全ノード fresh(gaps.py の frontier_size が 0 かつ stale が 0 かつ donor キュー空)のときだけ。そのときも dead-end にせず state report を出す: open gap(gaps.py 出力)、relatedness で見えた未探索連結、donor キューの次候補、TTL 満期予定、昇格した idea 候補。refresh を schedule し、次の TTL 満期で自動再オープンする。

「用語がもう無い/回しても意味がない」は出力しない。frontier はグラフと他分野から生むのでそれは起きない。起きたら frontier 生成源のどれかが動いていない(gaps を読んでいない、relatedness を飛ばした、donor キューが空のまま)。

## human への投げ
人に投げるのは向きの変更依頼だけ: 新 donor 領域、新制約、打ち切り明示。継続可否は問わない。
