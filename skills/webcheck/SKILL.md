---
name: webcheck
description: >-
  Drive a local web page over Chrome DevTools Protocol to self-verify UI that static checks miss - mount, click, evaluate, assert, console-error capture. Headless by default. Triggers: "CDP でテスト", "ブラウザで自己検証", "/webcheck".
---

ローカルの web ページ(自作の workbench・view・SPA)を実 Chrome で開いて DOM/JS を実測し、
「実ブラウザでのみ出る」不具合を捕まえる自己テストの器。node --check や cheap gate では届かない類
── タブは開くが中身が mount しない・console error 0 の race・click 後の状態遷移・poll 反映 ── を
Runtime.evaluate で見る。chatgpt.com を叩く chatgpt-web とは別物(あちらは署名済みプロファイルで
特定サイトを操作する道具)。ここは「自分の書いた画面が本当に動くか」を CDP で検収する汎用ハーネス。

## いつ使う
- UI を実装/変更して「静的 check は通るが実ブラウザで壊れていないか」を確かめたい時。
- inline script の定義順・非同期 mount・poll 反映・イベント配線など、DOM を実際に描かないと出ない挙動の検収。
- 使わない: 純粋なロジック/純関数(単体テストで足りる)・特定リモートサイトの操作(chatgpt-web 等の専用 skill)。

## 書き方(check スクリプト)
`lib/cdp.mjs` の `withPage(url, fn, opts)` に検証を書く。Chrome の起動/attach/後始末は withPage が持つ。
`examples/mount-and-click.mjs` を雛形にコピーして始める。

```js
import { withPage, report } from '<webcheck>/lib/cdp.mjs';
const out = await withPage('http://localhost:8090/ivy', async (p) => {
  await p.waitFor(`typeof window.IvyTerm !== 'undefined'`);   // 依存が生えるまで poll(定義順に頼らない)
  const n = await p.eval(`document.querySelectorAll('.xterm').length`);
  await p.click('#someBtn');                                   // セレクタで click
  await p.sleep(4000);                                         // poll 間隔跨ぎ等
  const glow = await p.eval(`getComputedStyle(document.querySelector('.tab.tab-glow')||{}).animationName`);
  return { n, glow, errs: p.errors() };                        // fn の返りが withPage の返り
}, { port: 9361 });                                            // port は明示(並走時の衝突回避)
process.exit(report('MY CHECK', out.n >= 1 && out.errs.length === 0, out) ? 0 : 1);
```

page(`p`)の API:
- `p.eval(expr)` ── 式を評価して値を返す(同期/Promise どちらでも・await される)。式は返り値になる式1つ。
- `p.waitFor(expr, {timeoutMs,intervalMs})` ── truthy になるまで poll。mount race を踏まない基本手。
- `p.click(sel)` ── セレクタ要素を click(無ければ false)。
- `p.navigate(url, ms)` ── 別 URL へ遷移して settle。
- `p.sleep(ms)` / `p.errors()` ── console.error+未捕捉例外の要約配列(「error 0」の主張に使う)。
- `p._send/_sid/_events` ── 生 CDP の逃げ道(特殊検証だけ)。

opts: `port`(明示推奨)・`headed:true`(目視したい時)・`settleMs`・`launchTimeoutMs`・`chromePath`。

## 実行と検収の作法
- スクリプトは repo の scratchpad か tests/ に置く(この skill 内には置かない ── 器は汎用のまま)。
- 締めは `report(name, ok, detail)` で `<name> OK|FAIL` を1行 + 詳細 JSON、`process.exit(ok?0:1)`。CI/gate から拾える。
- 検収は「タブが出た」で止めない ── 中身(要素数・computed style・pane 到達・状態遷移)を実測する。
  過去の実例: 「タブは開くが xterm が mount せず console error 0」の race は実ブラウザ駆動でのみ捕まった。
- 事前にテスト対象の server が上がっていること(この skill は Chrome しか立てない)。落ちていれば呼び手が起こす。

## 前提と限界
- node 組込み WebSocket(node 22+)+ system の Chrome/Chromium。追加 npm 依存ゼロ。Chrome 未検出時は
  `WEBCHECK_CHROME` に実行パスを指定(候補は lib/cdp.mjs 冒頭)。CI 等で sandbox が要るなら `WEBCHECK_NO_SANDBOX=1`。
- ヘッドレスは IME 合成・実ハードウェア入力・GPU 依存の見た目を再現しない ── それらは owner の実機目視へ回す
  (headless で測れるのは「DOM/JS の状態と配線が正しいか」まで)。
- 既定ヘッドレス(`--headless=new`)。目視したい時だけ `headed:true`。

## 一次記述
- ハーネス本体 = `lib/cdp.mjs`(withPage/report・依存ゼロ)。雛形 = `examples/mount-and-click.mjs`。
- この skill は器のみを所有する ── 各 repo 固有の check は各 repo 側(scratchpad/tests)に書き、この lib を import する。
