# ADE: cleanup が未回収の成果を黙って消せた(main の操作事故2連)

- 症状1(w2): `adopt && cleanup` を1コマンドに連結して打ち、adopt が「parent dirty」で 500 したのに cleanup が先に通って worktree を削除。branch(ade/ade-w2-4)が残存していたため手動 merge で全量回収できた ── 紙一重。
- 症状2(w5): 直後、入れた祖先判定ガードの動作確認を「生きている worker」に対して実行。w5 は spawn 直後で commit ゼロ=branch は parent の祖先 → ガード素通り → 作業中の未 commit 変更ごと worktree が消えた。約15分の作業を喪失し再 spawn。
- 機構: cleanup(daemon /cleanup → runtime.cleanup)は「回収済みかどうか」を一切見ずに tmux kill+worktree/branch 削除を実行していた。
- 修正: /cleanup に force 無し時の2段ガード ── (a) branch に parent 未取り込み commit がある(merge-base --is-ancestor 失敗)(b) worktree に未 commit 変更がある(status --porcelain 非空)── どちらでも 409。検証は 409 が返る=非破壊、で行える。
- 誘発した親バグ: .ivy/serve.log が tracked で親 repo が常時 dirty になり adopt を弾いていた(untrack+gitignore 済み)。
- 教訓(main の手順として): ①破壊系と前段を && で連結しない ── 前段の結果を見てから打つ。②破壊系エンドポイントの動作確認を本物の作業対象でやらない ── 409 側(拒否)の確認はどのみち非破壊なのでそれで足りる。③「force しないと消せない」を器の既定にする(今回の修正)。
