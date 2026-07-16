# closeTab が Monaco editor を dispose せず、開閉のたびに窓全体が重くなる

## 症状
長時間使い込んだ窓(ファイルを何度も開いては閉じる)ほど、無関係な操作(小さい md を開く・トグルする・
打鍵する)までもが数百ms〜数十秒級に劣化していく。窓を作り直す(タブを全部閉じて開き直す、または
リロードする)と直る ── 「劣化するが、作り直せば戻る」という形が特徴。

## 機構
`closeTab`(templates/workbench.html)は端末タブの `_ivyTerm.dispose()` は呼んでいたが、md/code/html
タブが `ensureEditor()` で作った Monaco `editor` インスタンスには対になる破棄処理が無かった:

```js
function closeTab(key){
  ...
  var el = tabEls[key];
  if (el) {
    if (el._ivyTerm) { try { el._ivyTerm.dispose(); } catch(e){} el._ivyTerm = null; }
    el.remove(); delete tabEls[key];    // ← DOM からは消える
  }
  ...
  delete tabs[key];                     // ← tab オブジェクトへの参照も切れる
  ...
}
```

`el.remove()` は DOM ノードを外すだけで、Monaco の `editor` インスタンス自体は `monaco.editor.create()`
が内部で保持しているグローバルレジストリ(`monaco.editor.getEditors()` で列挙できる)に residual として
残り続ける。DOM から切り離されていても JS 参照は生きているため GC もされない ── 純粋なメモリ/リソース
リークで、開閉のたびに1個ずつ積み上がる。

## 実証手順(P6 の leak-check の要約)
1. 同じ code ファイルをタブで開いて閉じる、を N 回繰り返す。
2. 毎回 `window.monaco.editor.getEditors().length` を読む。
3. 結果: 1,2,3,...,N と単調増加(N=8で8個)。全個体が `document.contains(dom)===false`(DOM からは
   detach 済み)なのに `monaco.editor.getEditors()` には残り続けることを確認。
4. さらに、巨大 fixture(387KB・68行・最長行 109,308字)を開いて打鍵+スクロールしてから閉じる、を
   数回繰り返した状態で無関係な小 md(6KB)を開くと、open 完了までに **17-25秒** かかることを実測
   (通常は 30-100ms)。リーク単体・小さめの leak 数(3-8個・触っていないコンテンツ)では軽いままだった
   ため、「leak の蓄積」+「巨大/長時間触ったコンテンツを含む leak」の組み合わせで劣化が跳ねる形と見られる
   (完全解明ではないが、dispose を足すことで根本(=リーク自体)は塞がる)。

## 修正
`ensureEditor()` が editor を確定させる2箇所(monaco 生成成功時・fallback textarea 生成時)の両方で
`tab._editor = editor` を持たせ、`closeTab` の削除処理の並びに対になる破棄を足した:

```js
try { if (t._editor) t._editor.dispose(); } catch (e) {} t._editor = null;
```

fallback textarea 経路の `editor` は元々 `dispose(){}` の noop を持っていたため、同じ経路に乗せても
安全(何も壊れない・単に何もしない)。

## 関連 ── 「定義と呼び出しを対で見る」の変種
端末(`_ivyTerm`)は生成時から `dispose()` の対を持っていたのに、Monaco editor だけ対を書き忘れていた。
この repo の傷「定義と呼び出しを対で見る」の変種として、「生成(create/ensureXxx)と破棄(dispose/close)を
対で見る」も同じ穴の形であることが分かる。新しい長寿命リソース(editor・worker・observer・connection 等)
を `ensureXxx()` で作る実装を足す時は、それを閉じる経路(`closeTab` 等)に対になる破棄コードがあるかを
同じ commit で確認する。
