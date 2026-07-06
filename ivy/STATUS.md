# STATUS — Ivy(2026-07-07)

現在地: P1 done → dogfooding 中(既定 repo = ivy 自身)。owner の刺しを4巡畳み、UI は当初設計からかなり動いた。commit 規約(成果物更新=commit)適用開始。

- 形(現在): 中:右 = 1:2 固定(右=grill 常設・選択 repo の decision-* のみ)。左 = overlay サイドバー(左上 ☰、repo 状態 notice + Files ツリー)。repo を選ぶとその live view がタブに自動で開く(Views 一覧は廃止)。ヘッダ = ☰・Ivy・repo 選択のみ。
- 送信(現在): view の右下1個に一本化。view の送信成功が親へ 'ivy:sent' → workbench の自由記述(⌥クリック刺し含む)が相乗りで流れる。バッジは常設文言なし・結果のみ。
- view の chrome: ヘッダ・バナー・凡例・footer・太字は全廃(briefing テンプレにも反映)。
- serve: :8090(ivy-serve.py ── scan/repos/ls/file/raw/open/upload + file/save、全応答 no-store、iframe は buster 付き)。:8078/:8079 も no-store で稼働。
- grill: .ivy/decision-ivy-dogfooding.html が 8 done / 0 open で完走(凍結は終端の号令待ち)。konkyo-taiwa(lab)は現行形式に焼き直し済み・回答待ち。
- watcher: 横断1本(全 repo の空 strikes を見張る・他 stream の非空 queue は横取りしない)。
- bugs/: 3件(旧世代 view・ブラウザキャッシュ・二重送信)。
- P2 ①②③ done(2026-07-07): 刺し層 = strike-layer.js 単一ソース(gen=2・マーカー展開・rebake 手順4・serve 時展開)/ 選択 box に ⚠旧世代 / 横断 strikes watcher 一本化。
- 次: doctrine 反映(owner ratify)ほか TODO Active。
