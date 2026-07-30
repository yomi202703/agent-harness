# TODO

未来の実行キュー。1項目1行、rationale は decisions へ。完了は decisions へ移し、ここから消す。
状態は Active(P0–P2)/ Deferred(各行に unblock トリガを明記)の2つだけ。

## Active

- (現状なし — 自作エミュレーターの実行キューは ~/Projects/hotaru/docs/TODO.md へ移管)

## Deferred

- 名前の再起動保持(P2)[トリガ: 再起動で名前が消えて実際に困ったとき] — profile 永続化で名前を跨がせる。
- claude 自動起動 escape hatch [トリガ: 毎回 `claude` 手打ちが煩わしいと感じたとき] — 副プロファイルの `-c` に claude を足す派生。
- テスト2(復元タブの未 fit 検証)+ launch barrier 拡張 [トリガ: 再起動復元後の狭焼けを実際に観測したとき]。
- IDE 化 [トリガ: IDE 的 UI(エディタ統合等)を作ると決めたとき]。split は 2026-07-01 cell モデルで実装済(decisions)。
- scar-dict の taxonomy(クラス分類)確定 [トリガ: 審査通過 entry が ~30 到達]。
