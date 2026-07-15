# Monaco の言語 worker が baseUrl 二重 vs で全滅(静かに劣化)

- 発見: 2026-07-15(ADE 退役 Phase 0 で Monaco ローダーを ADE から救出し、初めて e2e で console error を見た時)。
- 混入: 2026-07-13(Monaco 導入時)。ADE の diff ビュー用に書かれ、以後 workbench の file/code タブが相乗り。

## 症状
ファイルを Monaco で開くと console に例外3件。

```
Failed to execute 'importScripts' on 'WorkerGlobalScope':
The script at 'http://localhost:8090/vendor/monaco/vs/vs/language/typescript/tsWorker.js' failed to load.
```

`vs` が二重(`/vendor/monaco/vs/vs/...`)。実在は `/vendor/monaco/vs/language/typescript/tsWorker.js`(curl 200・二重の方は 404)。

## なぜ静かだったか
エディタは mount するし、シンタックスハイライトも効く(メインスレッドの単純トークナイザが担う)。死ぬのは worker が要る所だけ ── JS/TS の補完・型診断・md や json の言語サービス。**エラーは console にしか出ず、画面は「普通に動いている」ように見える**。owner は「Monaco なのに補完が出ない」と感じても、壊れているとは気づけない。

e2e で console error を 0 と規定して初めて表に出た。

## 原因
`MonacoEnvironment.baseUrl` は worker 内 AMD ローダーが `vs/language/typescript/tsWorker` のようなモジュール ID を解決する**根**。つまり `vs` の**親**を指す必要がある。ところが1つの変数 `base` を baseUrl と importScripts の両方に使い回していた:

```js
var base = location.origin + '/vendor/monaco/vs';   // ← vs 自身を指している
"self.MonacoEnvironment={baseUrl:'" + base + "'};" +
"importScripts('" + base + "/base/worker/workerMain.js');"
```

- importScripts 側は `/vendor/monaco/vs/base/worker/workerMain.js` で**正しい**(だから worker は起動する)。
- baseUrl 側は `/vendor/monaco/vs` が根になり、`vs/language/...` を足して `/vendor/monaco/vs/vs/language/...` = 404。

2つの異なる根を1変数に兼ねさせたのが誤り。worker が起動してしまうぶん、失敗が「起動後の遅延した importScripts 404」になり、初期化の失敗として表に出なかった。

## 修正(2026-07-15・templates/monaco-loader.js)
根を分ける。

```js
var root = location.origin + '/vendor/monaco/';   // baseUrl = vs の親
"self.MonacoEnvironment={baseUrl:'" + root + "'};" +
"importScripts('" + root + "vs/base/worker/workerMain.js');"
```

## 傷(scar)
- **1つの変数に2つの意味の根を兼ねさせない**。「資産の根」と「特定ファイルへのパス」は別物。片方が正しく動くと、もう片方の誤りが隠れる。
- **mount したら動いている、ではない**。GUI 部品は劣化縮退(graceful degradation)するので、主要機能が生きたまま副次機能だけ死ぬ。console error 0 を e2e の受け入れ基準に入れていなければ、この2日間ずっと気づけなかった。
- **相乗りは検証を素通りさせる**。この loader は ADE 用に書かれ workbench が相乗りした。ADE の diff ビューは e2e で console error を見ていなかったため、workbench 側も一度も検査されなかった。所有者が曖昧なコードは誰の受け入れ基準にも入らない。
