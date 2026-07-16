# ivy strike webview PoC

ivy の刺し層(canonical = `templates/strike-layer.js`)を Cursor(VS Code fork)の webview panel で
生かせるかを実証する最小 VS Code 拡張。路線転回(workbench → Cursor+拡張)の kill switch。
build 無し・npm 依存ゼロ(vscode API + node builtin のみ)。

## 何を確かめる PoC か

webview の `location.protocol` は `vscode-webview:` で、素の刺し層は http/https 以外を dead() して即死する。
この拡張は次の3点で刺し層を webview で生かす:

1. 表示時に view HTML の刺し層マーカー領域を canonical(現 gen)で再展開する ── disk の view が古くても
   常に webview 分岐入りの canonical を注入する。
2. 刺し層より前に adapter を注入し、`main[data-strikes]` に `data-ivy-face="webview"` を立てて gen=18 の
   protocol ガードを迂回させる。
3. adapter が `/file`・`/save` の2経路だけ `fetch` を shim する(下記 経路A/B)。

## Cursor での起動手順(手動)

1. ivy-serve が :8090 で生きていること(経路A の宛先。無くても経路B で動く)。
2. Cursor を拡張開発ホストで開く:
   ```
   /Applications/Cursor.app/Contents/MacOS/Cursor \
     --extensionDevelopmentPath=/Users/<you>/.claude/skills/ivy/extension \
     --new-window
   ```
   (owner のプロファイルを汚したくない検証では `--user-data-dir=<使い捨て>` も付ける)
3. コマンドパレット → `Ivy: Open view (strike webview PoC)` → view を選ぶ。
   - 設定 `ivy.root`(既定 `~/.claude/skills/ivy`)配下の `.ivy/*.html` が候補。
   - 設定 `ivy.server`(既定 `http://localhost:8090`)が経路A の宛先。
4. webview 内で範囲選択 → 刺しカード → Queue。`<ivy.root>/.ivy/<view>.strikes.md` に
   `- [文:…] メモ: … ⟦…⟧` が焼かれる。

env 種(e2e 用の seam・人の導線は増やさない): `IVY_POC_ROOT` / `IVY_POC_SERVER` / `IVY_POC_AUTOOPEN`
(起動時に指定 view を QuickPick を経ず自動で開く)。

## 経路A / 経路B の結果(2026-07-16 実測)

adapter は `/file`・`/save` を「経路A を先に試し、失敗したら経路B」で解決する。

- 経路A = `http://localhost:8090` への絶対 fetch。**ブロックされる(本命ではない)。**
  webview は `vscode-webview://` origin で、ivy-serve の CORS 反射は scheme が http/https の
  ローカル origin だけを echo する(`_local_origin`)。よって `vscode-webview:` には
  `Access-Control-Allow-Origin` が付かず、cross-origin fetch の読取がブラウザに拒まれる
  (`/save` は非単純リクエストで preflight OPTIONS → ivy-serve は 501)。
  実測(e2e_webview): `aTry:2, aOk:0, aFail:2`(`"Failed to fetch"`)。
- 経路B = `postMessage` → 拡張ホストが fs 直読み書き(sha12 楽観ロック・`.ivy/` 配下の実在
  `*.strikes.md` 限定・新規作成しない・traversal 拒否)。**成立(本命)。**
  実測(e2e_webview): `bTry:2, bOk:2`(`/file` 読み + `/save` 書き)。

結論: **本命は経路B。** ivy-serve に CORS を足せば経路A も生かせるが、server は live service 枠(この
PoC の範囲外)。経路B は server 非依存で完結するので、路線転回の土台としてこちらが素直。

## テスト

- `node tests/webview_bridge.mjs` ── 拡張ホスト外で純関数(sha12 / マーカー再展開 / 経路B の書き先
  ガード / handleBridge の /file・/save を server と同一セマンティクスで)を実射。
- `node tests/e2e_webview.mjs` ── 実 Cursor を使い捨てプロファイルで起こし、CDP で webview 内を駆動:
  表示 → 範囲選択 → カード → Queue → fixture の strikes に現行形式の行、を assert。経路A/B の
  試行/成否(`window.__ivyRoute`)も出力する。実 :8090 と実 strikes には触れない(fixture は tmpdir)。
