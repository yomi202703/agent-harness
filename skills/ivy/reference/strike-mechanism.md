# 刺し機構 ── view を配信し、刺しを焼き、言われたら畳む

全 genre(logic / review)に共通の仕組み。ivy 本体が持つ単一ソース。genre ごとに違うのは中身の見せ方と畳み方だけで、この配線は同じ。刺し層の canonical 実装は ivy/templates/strike-layer.js(手写しコピー禁止・配信時にマーカー展開)。

## view の中身の契約(logic)

様式は house style(`harness/global/reference/visual-design.md`)+ reference/design.md が持つ。中身は:

- 源は今のコード/設計/プロンプトで、台帳ではない。決めごと・計画は混ぜない ── それは grill。
- 端から端まで実データを1本通したトレースを1つ入れる。
- 駆動プロンプトがあれば逐語で全文埋め込み、要約しない(逐語ブロックは `data-src` で元 .md へ書き戻る・下記 Cmd+S 経路)。
- agent の返答は本体に足さない ── 本体は「今どう動くか」に純化する。

## 型は pull ── 押し付けない

人が刺す → その瞬間に strikes ファイルへ焼かれる → 人が端末の claude に「刺した」と言う → claude が読んで畳み、0 バイトに戻して捌いた印にする。

送信ボタンは無く、起こす層も持たない ── claude は同じ画面の端末に居るので、刺しは pull で足り、配達も起床も宛先解決も問題として存在しない。agent の返答面はその端末そのもの。

「モデルが賢くなったら消せるか」の反肥大 gate に照らして、protocol を足さない ── claude は「言われたら strikes を丸ごと読む」だけでよく、差分印を機械で持たない。

## 刺し(strike / note-layer)

- view を焼く/更新する時、`<main>` の `data-strikes` に repo ルート相対の `.ivy/<genre>-<slug>.strikes.md` を刻み、空ファイルを同時に作る。
- 配信越しに開くと任意の要素をクリックで一言が書け、Queue した瞬間に strikes ファイルへ入る。刺しUIは localhost 配信(http/https)時だけ起動し印刷には現れない ── 出荷物を汚さない。file:// で開くとその旨のバナーが出て何も保存されない。
- 左下の pill は「焼いた=claude がまだ畳んでいない刺し」の現物ミラー。未送信キューではない ── × で消すと strikes ファイルへ書き戻る。claude が畳んで 0 バイトに戻せば、次のリロードで pill も空に揃う。
- 逐語ブロックの Cmd+S(`data-src` → 元 .md へ書き戻す)は別経路 ── あちらは真実の .md の編集、こちらは生成物への刺し。
- genre 差は `<main>` の data 属性で strike-layer.js に渡す(data-strike-header / data-sent-msg / data-serve-cmd / data-strike-alt / data-strike-float)── コード分岐を持たない。

## 配信

- `sh ~/Projects/ivy/.ivy/serve.sh [port]` で :8090(ivy-serve.py が配信+保存受け・口の契約はファイル冒頭コメントが一次記述)。serve.sh が cwd を .ivy に固定してから exec する ── 手起動で cwd を誤ると ROOT がずれ /file が 404 になり刺しが焼けない。serve.sh 経由を既定にする。
- ivy が配信できない外部 repo の view は、その repo 自身の server が配信し、ivy は lsof 集約で iframe に載せる(reference/aggregation.md)。

## 書き戻しの宛先 ── origin=server=ROOT

刺しは配信元の `/save` へ相対 POST で戻り、その server の ROOT 配下しか書けない。よって view も write-back も repo 分離が構造で保証されている ── 別 repo の workspace へ落ちることはない。

集約(:8090 の workbench が lsof で他 repo の view を iframe 表示する層・aggregation.md)は display 専用。全 repo が並んで見えても、刺しの宛先は常に「その view を配信している server」── 窓の側で repo を選ぶ概念は無い。

## 畳む

- 人に「刺した」と言われたら strikes を丸ごと読み、各指摘をソースと突き合わせて畳む。訂正なら中身を直す。指摘がソース側の問題を暴いたら、コードを黙って直さず TODO に浮上させる。
- 畳んだら該当 strikes を空(0 バイト)に戻し、ページを上書きする。live reload(SSE)が乗っているので、人は手を触れずに新版を見る。
- session 頭で非空の strikes があれば、言われなくても一瞥して畳む ── 起こしてくれる物は無いので、ここが唯一の拾い所。

## 3点検証(焼き上げ確認・別ゲートにしない)

配信した上で機械確認する。どれか欠ければ刺しは焼けない ── その状態で人に渡さない。

1. strikes 空ファイルが view の隣に実在。
2. `curl -s -o /dev/null -w '%{http_code}' 'http://localhost:<port>/file?src=.ivy/<genre>-<slug>.strikes.md'` が 200。
3. 刺し層が実行時に注入する上部バー(`class="lv-bar"`)が DOM に出る ── `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --virtual-time-budget=2000 --dump-dom http://localhost:<port>/<genre>-<slug>.html | grep -c 'lv-bar'` が 1 以上。配信時でなく inline script が実行時に注入するので、raw curl の grep でなく rendered-DOM(virtual-time-budget で JS を走らせる)で見る ── curl では常に 0 に見える。

## 刺し層が持つ他の機構

- text-range 刺し: 選択文字列の mouseup で range anchor(commonAncestor の CSS selector + start/end の {selector,path,offset})を作り、strikes 行に `- [文:<抜粋>] メモ: <note> ⟦<target JSON>⟧` で機械部を併記(parse↔serialize 対称)。畳む agent は selector/抜粋から本文の一文を特定する。
- layout 監査: 描画後(fonts.ready→rAF×2)に page/element の水平 overflow・clipped-text を検査し /api/layoutreport へ(<view>.layout.json・strikes と混ぜない=人の刺しの畳みと機械所見のレビューを分離)。error は上部バナーで報せる。同一所見は signature で再送しない。判定器は lavish artifact-sdk.js(MIT)からの移植。
- live reload: SSE /api/viewevents が view の mtime を1秒間隔で監視し reload を押す。刺し層が受けて scroll を sessionStorage に保存→location.reload()→復元。agent が畳んだら手を触れず新版が出る。
