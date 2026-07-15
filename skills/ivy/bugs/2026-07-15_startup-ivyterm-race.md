# startup の window.IvyTerm 未定義 race ── claude 常設端末が mount しない

## 症状
Phase 0(claude 常設)で主 script 末尾に `if (screen === 'work') openTerminal('main','▤ claude')` を
足したが、起動時にタブ見出し「▤ claude」は出るのに端末本体(xterm)が mount しない。console error 0。
renderTabBody の term 分岐が `else` に落ち "端末コンポーネント未載" note を出していた(headless/headed 両方)。

## 原因
`window.IvyTerm` の定義(`window.IvyTerm = { mount, ready }`)は ivy-term.js マーカー展開で
配信 line ~6321 = 主 script(startup 呼び出しは line ~2865)より後の inline script。よって startup で
即 openTerminal('main') が走る瞬間には window.IvyTerm が まだ undefined ── renderTabBody(line ~1176)の
`if (window.IvyTerm)` が false で mount をスキップする。termBtn/⌘` の端末は数秒後の操作なので IvyTerm 済みで
動いていた ── startup 即時呼び出しだけが race を踏む。

## ガード(修正)
startup の open を window.IvyTerm 定義まで poll して遅延:
`if (screen==='work') (function boot(){ if(window.IvyTerm){openTerminal('main','▤ claude');return;} setTimeout(boot,30); })();`
inline script の順序に依存せず、定義された瞬間に開く。

## 再発チェック
- 主 script 内で startup 時に window.IvyTerm / window.monaco 等「後方 inline script で定義される依存」を
  即時参照する新規コードを足す時は、定義完了を待つ(ready poll / load イベント)。inline 定義順に頼らない。
- 検出は CDP 実操作(tests/e2e_*.mjs 型)で「タブは開くが中身が mount しない・console error 0」を見る。
  静的 check(node --check)や cheap gate では出ない ── 実ブラウザ駆動でのみ捕まる類。

## 経緯
2026-07-15。Phase 1(CJK)の CDP 検証中に端末 mount 不成立で発覚。decisions 2026-07-15 参照。
