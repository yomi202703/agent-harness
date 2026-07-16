# Monaco loader が失敗した Promise を永久にキャッシュし、reload まで全タブが簡易エディタに落ちる

## 症状
owner 報告: `.sh` が簡易エディタ(textarea)で開き、しかも途中で途切れて見える。Monaco が正常に動く
はずの環境でも、一度これが起きると reload するまで**どのファイルを開いても**簡易エディタのまま
戻らない(md/code どちらも道連れ)。

## 機構
`templates/monaco-loader.js` は `window.IvyMonaco.ready()` の結果を `_p` にキャッシュし、以後の呼び出し
は同じ Promise を返す(= 1回だけロードする設計):

```js
var _p = null;
function ready(){
  if (_p) return _p;
  _p = new Promise(function(resolve, reject){ ... });
  return _p;
}
```

問題は `_p` が **rejected な Promise もそのままキャッシュし続ける**こと。一度でも `<script src="/vendor/
monaco/vs/loader.js">` の読み込みや `require(['vs/editor/editor.main'], ...)` が失敗すると、`_p` は
rejected のまま固定され、以後どのタブを開いても `monacoReadyOrNull().then(...).catch(...)` が即座に
catch へ落ちる ── ページを reload して `_p = null` の初期状態に戻すまで、Monaco は二度と使われない。

`templates/workbench.html`(bugs/2026-07-16_external-fallback-sticky.md)と同型の穴: 「一度の失敗を
恒久状態として握り続け、元へ戻る経路が無い」。external fallback は tab 単位の粘着だったが、こちらは
loader が単一のグローバルキャッシュを持つため **全タブ**が道連れになる分、影響範囲が広い。

追加で2つの副症状があった(いずれも fallback 面側):
- fallback textarea(`.md-edit`)が「自分が fallback である」ことを一切言わない ── 見た目は普通の
  簡易テキスト欄で、owner からは「なぜ Monaco でないか」が分からない。
- CSS が `max-width:900px; min-height:58vh; resize:vertical` で、ペイン全体を埋めていなかった ──
  横は 900px で頭打ち、縦は「最低 58vh」止まりでペインの実高に追随せず、内部スクロールが生まれて
  「途中で途切れて見える」の正体になっていた。

## 毒の入り方
典型的な入り方は server 再起動と Monaco 読み込みタイミングの重なり。:8090 を立て直す最中に
`/vendor/monaco/vs/loader.js` の fetch が connection refused / 404 で失敗する。その一瞬を踏むと
`_p` が rejected のまま固定され、server が復旧した後も(loader.js 自体は普通に読めるようになっていても)
二度と再試行されない。

## 修正
1. `_p` 生成直後に側鎖で `_p.catch(function(){ _p = null; });` を付ける。この回の呼び手には rejected
   をそのまま返す(既存の `.then().catch()` は無傷)が、次に `ready()` が呼ばれた時は `_p` が null に
   戻っているため新しい Promise を作って再試行する。
2. 再試行時の二重注入ガード: 前回 `<script src=".../loader.js">` の読み込み自体は成功していた(AMD の
   `window.require`/`require.config` が既に生きている)場合は `<script>` を足さずに直接
   `require(['vs/editor/editor.main'], ...)` を呼ぶ。loader.js 自体が失敗していた(`window.require`
   が未定義)場合だけ `<script>` を新しく足す。
3. `workbench.html` の fallback textarea: 「簡易エディタで表示中 ── Monaco の読み込みに失敗。タブを
   開き直すと再試行」の注記を textarea の上に控えめに浮かせる(external の `.ef-reason` と同じ思想)。
4. `.md-edit` の CSS を `width:100%; height:100%` に直し、`max-width`/`min-height:58vh` を撤去
   (`resize` も `vertical` → `none` ── ペイン全体を埋めるなら手動リサイズは無意味)。

## 同型の傷: external-fallback-sticky
`bugs/2026-07-16_external-fallback-sticky.md` と全く同じ形の傷が2箇所目に出た ──
**fallback を書いたら、元へ戻る経路(heal)を同じ commit で設計する**。fallback 自体は「失敗した時の
面」として正しいが、「失敗の記録(type='external' / `_p` のキャッシュ)を恒久化する」実装は、
一時的な失敗を無期限の劣化に変えてしまう。fallback を書く時のチェックリストに「この fallback 状態は
何をトリガに元へ戻るか」を必ず1行足す。
