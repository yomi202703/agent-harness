# B10 — タブの注意表現がタイトル/色に残骸を残す

- 症状: サイドバーのタブに赤い下線(Tabby の tab.color 描画)、または `● ` 前置がタイトル文字列に焼き残る。どちらもユーザー判断で廃止済み。
- ガード(2026-07-01 更新): タブ単位の完了表現は tab-header 要素への CSS クラス `claude-attn`(box-shadow の脈動)のみ。`tab.color` にも `customTitle` にも一切触れない(タイトル文字列を書き換えない=退避/復元の残骸を作らない)。旧 setIndicator の `● ` 前置 + origTitle 退避、ATTN_COLOR / origColor は撤去済み。
- 所在: injectGlowStyle(`tab-header.claude-attn` の CSS)/ setHeaderGlow(class の付け外しのみ、title/color 不変)。
- 再発チェック: タブの注意表現を増やすとき `tab.color` や `customTitle` 書き換えを再導入しないこと。表現は tab-header の CSS クラスに閉じる。
- decisions: 2026-06-27「タブの赤色を廃止し ● のみに」/ 2026-07-01「大改修: full-tab + タブヘッダ glow」(● 前置も撤去し CSS glow へ)。
