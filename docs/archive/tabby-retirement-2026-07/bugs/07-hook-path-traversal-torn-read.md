# B07 — hook のパストラバーサル / 途中読み

- 症状(潜在): 非数値の TABBY_PANE_PID がパス要素として悪用される余地(例 `../../foo`)。プラグインがフックの書き込み途中の空/半端なファイルを読む。
- ガード:
  - pid キーは zsh 数値グロブ `[[ "$TABBY_PANE_PID" == <-> ]]` で検証。非数値は拒否して cwd-sha フォールバック。
  - 書き込みは `tmp=.tmp.$$.$RANDOM` → `mv -f` のアトミック。
  - `umask 077` ＋ STATE_DIR を `chmod 700`。
- 所在: ~/.local/bin/tabby-claude-hook(`<->` 検証 / tmp+mv / umask / chmod)。
- 再発チェック: フックのキー生成で数値検証を外すとトラバーサル復活。書き込みを `>` 直書きに戻すと途中読みが復活。
- decisions: 2026-06-28「pid join 実装の外部レビュー反映」(hook)。
- 関連: 要注意(クロスファイル契約 — env 名/パスは TS 側と二重定義)。
