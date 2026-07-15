# ADE の3秒 poll が全再描画 → チカチカ+スクロールが上に戻される

- 症状(owner 2026-07-09 朝): chat の transcript を下にスクロールすると上に戻される。画面全体がチカチカする。
- 機構: poll のたびに renderAll() = sidebar/center/rightbar を innerHTML で総入れ替えしていた。
  内容が同じでも DOM が作り直され、(1) 再ペイントでチラつく (2) スクロール位置が要素ごと破棄される。
  chat pane も transcript を毎 tick 総入れ替えしていた。
- 修正: (1) poll では stateSig(見た目に効く state の要約)が変わった時だけ sidebar/statusbar を描く。
  center/rightbar はユーザー操作時のみ。(2) chat は html 差分がある時だけ入れ替え、読んでいる途中
  (atBottom でない)は scrollTop を保存して戻す。(3) sidebar も .sb-list の scrollTop を保存。
- 教訓: 「ポーリング=再描画」を直結しない。描画は差分がある時だけ・スクロールは常に保存。
