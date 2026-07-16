# ivy-cursor

ivy の差別化(view を読む・刺す・鮮度と刺しを見る)を Cursor(VS Code fork)へ移植した拡張本体。
路線転回(workbench :8090 の窓 → Cursor + 拡張)の段階2 成果物。build 無し・npm 依存ゼロ
(vscode API + node builtin のみ)。

刺しは経路B(webview → postMessage → 拡張ホストが fs 直書き)で焼く ── **server(:8090)非依存**。
段階1 で経路A(webview から :8090 への絶対 fetch)は vscode-webview: origin が server の CORS 反射に
載らず構造的に不成立と確定したため、撤去済み。

## 何ができるか

- **view 一覧(activity bar の Ivy)**: workspace folders の `.ivy/*.html` と設定 `ivy.root`(既定
  `~/.claude/skills/ivy`)の union を TreeView に出す(実パスで重複排除・`.seen.html` 除外)。
  各行に **freshness**(rebake の `data-hash-src` 規約と同一計算で fresh/stale。鮮度規約を持たない
  view は表示しない ── 嘘の freshness を出さない)。行クリックで webview panel に表示。
- **刺し層(webview)**: 範囲選択 → 刺しカード → Queue で `<root>/.ivy/<view>.strikes.md` に
  現行と同じ形式(`- [文:…] メモ: … ⟦…⟧`)で焼かれる。canonical(`templates/strike-layer.js`)の
  今の版を表示時に注入するので、disk の view が古い gen でも常に最新の刺し層で動く。
- **刺しミラー(status bar)**: 非空 `*.strikes.md` の刺し行合計を「刺し N」で表示(0 なら非表示・
  クリックで該当 strikes を開く)。これは表示鮮度だけ ── 送信・agent 起床・宛先解決の押し付け層は無い。
- **live reload**: `.ivy/*.html` が変わると開いている該当 webview を再構築する(rebake 後の自動反映)。

## owner の install / uninstall(3手以内)

1. Cursor を一度終了。
2. `sh ~/.claude/skills/ivy/extension/install.sh`(`~/.cursor/extensions` にこの拡張への symlink を張る・冪等)。
3. Cursor を起動 ── activity bar の Ivy アイコンから view 一覧。

アンインストール: `sh ~/.claude/skills/ivy/extension/install.sh uninstall` → Cursor 再起動。

（install.sh は symlink を張るだけで build も npm も走らない。拡張の編集は Developer: Reload Window で即反映。）

## 設定

- `ivy.root`(既定 `~/.claude/skills/ivy`): workspace folders に加えて view 一覧・刺しミラーの対象にする
  ivy skill dir。空なら既定を使う。

## テスト

- `node tests/webview_bridge.mjs` ── 拡張ホスト外で純関数を実射(sha12 / マーカー再展開 / 経路B の書き先
  ガード / handleBridge の /file・/save を server と同一セマンティクスで / freshness 計算 / 刺し行数え /
  view 列挙の重複排除)。gate(`sh .ivy/gate.sh`)に載る。
- `node tests/e2e_webview.mjs` ── 実 Cursor を使い捨てプロファイルで起こし、CDP で webview 内を駆動:
  表示 → 範囲選択 → カード → Queue → fixture の strikes に現行形式の行 → html 変更で live reload、を assert。
  実 :8090・実 strikes には触れない(fixture は tmpdir・使い捨て `--user-data-dir`)。

## 内部 seam(人の導線は増やさない)

env: `IVY_POC_ROOT`(`ivy.root` の上書き ── e2e の fixture root)・`IVY_POC_AUTOOPEN`(起動時に指定 view を
決定的に開く)。e2e_tree の `IVY_ROOT` と同格。
