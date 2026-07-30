# orchestrate 再設計 ── 問い木(2026-07-17 決着・凍結)

きっかけ: owner の観察「yolo で e2e にいい感じに進めてほしいだけの時にも orchestrate(5体パイプライン)が発火して非常に遅い。もっと簡略化するか、別の雑に使える skill が要るのでは」。

## 関門

- 生まれる目に見える変化: 「yolo」「いい感じに進めて」で agent 5体の直列パイプラインが立たなくなり、体感の待ち時間が消える。作業量は小さい。通過。

## 決まったこと

- yolo の発火配線は orchestrate/SKILL.md の description 1行。ここから「yolo」を外せば誤発火は止まる。
- 遅さは設計コスト: cold-context worker の到着税 × 体数、implementer→reviewer→fixer→re-reviewer の直列チェーン、main の小修正禁止。decisions 2026-07-06 に「2ステップ委譲は総トークン非節約」の実測記録あり。
- Iron Law「単独 task も worker に渡す」は DESIGN-OPINIONS「委譲は breadth にだけ使う」と矛盾していた。
- superpowers 由来はローカル台帳に記録なし(出自は ivy ADE + 旧 /implement 統合)。判断に影響しない。
- Q1(yolo の受け皿): 薄い /yolo skill 新設で決着(owner 選択、2026-07-17)。「雑に進めて」の意味論(確認なし・main 直実装可・最後に e2e 確認・忠実報告)を1枚に固定する。
- Q2(本体の処遇): Iron Law を DESIGN-OPINIONS に揃えて緩めることで決着(owner 選択、2026-07-17)。単独・逐次 task の強制委譲を削除し、review round を task の重さに比例させる。

計画: `_dev/plan/reshape.md` に落とした。
