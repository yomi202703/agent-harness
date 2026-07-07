# 畳んだ刺しが browser 残留 state で再送される

- 症状: workbench の刺し(「iien!」)を agent が畳んで strikes を 0 バイト化した後、owner が別 view(grill 木)で送信すると、畳んだはずの刺し行が workbench.strikes.md に再出現した(2026-07-08)。
- 機構: strike-layer は state[key] の note を送信のたび全量 serialize して /save する。畳みはファイル側だけで、開きっぱなしのページの note 入力欄(DOM)には旧文言が残る。'ivy:sent' 相乗り(view 送信→workbench も送る)で旧 note が丸ごと再送された。
- 含意: 「畳み=ファイルを空にする」だけでは半分。browser 側の残留 state が次の送信で復活する。localStorage の下書きは送信成功時に消しているが、DOM の入力欄は消していないのが穴。
- 修正候補: 送信成功時に各 note 欄と自由記述を空にする(送った=手元から出た、の意味論)/ もしくは送信前に server の現内容と突き合わせて畳み済み note を落とす。
- 状態: 修正済み(2026-07-08・strike-layer gen=3)── 送信成功時に全 note 入力欄と自由記述を空にする(送った=手元から出た)。409/失敗時は保持のまま(再送できる)。
