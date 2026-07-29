/* check_linebreaks.js - 日本語の行が語の途中で折れていないかを数える(design unit の検査)。

   なぜ要るか: 既定の行分割は仮名・漢字のどこでも折るので、長い和文は語の途中で割れる
   (約|束、言い|方、見|通し)。これは view を開いて眺めても気づけない ── 読み手は意味で読み、
   目が割れた語を勝手に修復するため。数で見るしかない。
   台帳の記載: harness/global/reference/visual-design.md「From an owner strike on Japanese
   line breaking (2026-07-27)」。

   仕組み: 文字ごとに Range を作り、上端の y が変わった位置=実際の改行位置を拾う。その位置が
   Intl.Segmenter('ja', {granularity:'word'}) の語の開始でなければ、語の途中で折れている。

   使い方: 対象ページをブラウザで開き、このファイルの中身を1式そのまま評価する。
   返り値 = {breaks, split, rate, samples}。split が改行数の数%を超えるなら
   body に word-break:auto-phrase を当て、当てた後に横はみ出しを測り直すこと
   (文節単位になると切れない塊が伸びるため)。
*/
(() => {
  const seg = new Intl.Segmenter('ja', { granularity: 'word' });
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const samples = [];
  let breaks = 0;
  let node;
  while ((node = walker.nextNode())) {
    const s = node.nodeValue;
    if (!s || s.trim().length < 8) continue;
    const starts = new Set([0, s.length]);
    for (const g of seg.segment(s)) starts.add(g.index);
    const range = document.createRange();
    let prevTop = null;
    for (let i = 0; i < s.length; i++) {
      range.setStart(node, i);
      range.setEnd(node, i + 1);
      const box = range.getBoundingClientRect();
      if (box.width === 0 && box.height === 0) continue;
      const top = Math.round(box.top);
      if (prevTop !== null && top > prevTop + 2) {
        breaks++;
        if (!starts.has(i)) {
          samples.push(s.slice(Math.max(0, i - 7), i) + '|' + s.slice(i, i + 7));
        }
      }
      prevTop = top;
    }
  }
  return JSON.stringify({
    breaks,
    split: samples.length,
    rate: breaks ? +(samples.length / breaks).toFixed(3) : 0,
    samples: samples.slice(0, 12),
  });
})()
