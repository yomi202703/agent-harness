# ADE の分割が実質死んでいた ── 未定義関数+iframe のドラッグ飲み

- 症状(owner 2026-07-09): タブの移動・分割・形を変える自由度が無い。1ペインずつしか見えない。
- 原因は2段:
  1. タブ右クリックの Split right/down が moveTabToSplit を呼ぶが、本体を書き忘れていた(参照だけ)。
     クリック → ReferenceError → 黙って無反応。console を見ない限り気づけない。
  2. terminal ペインは ttyd iframe が dragover を飲む(cross-origin iframe に HTML5 DnD は届かない)ので、
     「タブをペイン端へドロップして分割」も iframe の面積では死んでいた。
- 修正: moveTabToSplit 実装(タブを新ペインへ移す・空になった元 group は畳む)+
  dragstart で body.ade-tab-drag → iframe { pointer-events:none }(orca の .is-pane-dragging の翻訳)+
  空ペインに操作案内。
- 教訓: (1) menu 項目は生やした瞬間に1回クリックして通す(参照先の実在は構文チェックで出ない)。
  (2) iframe を含む面の DnD は「ドラッグ中だけ iframe を透明化」が必須 ── orca も同じ手を使っている。
