# B12 — グリッドが1ペインしか開かない(2x2 にならない)

- 状態: SUPERSEDED(2026-07-01)。full-tab 転換で buildGrid / pickPaneCount / create() のグリッド分岐を撤去したため、このガードが守っていたコードは現存しない。教訓(openNewTabForProfile の戻り値形状が Tabby バージョンで揺れる)は latent — 将来 split/グリッド/IDE 化で複数ペインを開く経路を再導入したら再び有効になる。それまでは非 load-bearing。経緯 decisions 2026-07-01。
- 症状: ＋ボタンで複数ペインを選んでも1ペインしか開かない。
- 原因(要約): `openNewTabForProfile` の戻り値が Tabby のバージョンで「SplitTabComponent 自身」か「中の端末ペイン」かで揺れる。旧コードは `topLeft.parent` 前提で、戻りが SplitTab 自身だと parent=null で即 return。
- ガード: 戻り値を両対応で判定。`typeof opened.splitTab === 'function'` なら opened を split・getAllTabs()[0] を first、そうでなければ opened.parent を split・opened を first。両方取れなければ中止。
- 所在: create()(opened の分岐 → buildGrid)。
- 再発チェック: 戻り値を片方の形だけ仮定して `.parent` 直参照に戻すと再発。Tabby 更新で戻り値形状が変わる可能性に注意。
- decisions: create() 内のコメントが一次(2026-06-28 のロード復旧後に初走行で判明)。
