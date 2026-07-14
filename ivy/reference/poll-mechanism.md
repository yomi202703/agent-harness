# poll 機構 — view を配信し、刺しで起きて畳む

全 genre(logic / decision / review)に共通の仕組み。ivy 本体が持つ単一ソース。genre ごとに違うのは中身の見せ方と畳み方だけで、この配線は同じ。刺し層の canonical 実装は ivy/templates/strike-layer.js(手写しコピー禁止・配信時にマーカー展開)。

## 刺し(strike / note-layer)

- view を焼く/更新する時、`<main>` の `data-strikes` に repo ルート相対の `.ivy/<genre>-<slug>.strikes.md` を刻み、空ファイルを同時に作る(genre = logic / decision / review)。
- 配信越しに開くと任意の要素をクリックで一言が書け、右下の送信で strikes ファイルに入る。刺しUIは localhost 配信(http/https)時だけ起動し印刷には現れない ── 出荷物を汚さない。file:// で開くと赤バナー(poll 不能)。
- 逐語ブロックの Cmd+S(`data-src` → 元 .md へ書き戻す)は別経路 ── あちらは真実の .md の編集、こちらは生成物への刺し。
- genre 差は `<main>` の data 属性で strike-layer.js に渡す(data-strike-header / data-sent-msg / data-serve-cmd / data-strike-alt / data-strike-float)── コード分岐を持たない。

## 配信

- `sh ~/.claude/skills/ivy/.ivy/serve.sh [port]` で :8090(ivy-serve.py が配信+保存受け・9口の契約はファイル冒頭コメント)。serve.sh が cwd を .ivy に固定してから exec する ── 手起動で cwd を誤ると ROOT がずれ /file 404 で poll が立たない。serve.sh 経由を既定にする。
- ivy が配信できない外部 repo の view は、その repo 自身の server が配信し、ivy は lsof 集約で iframe に載せる(reference/aggregation.md)。

## 宛先モデル ── 窓=セッション(新セッションのハマりどころ)

送信の宛先は「その view / workbench を配信している origin」= それを立てたセッション。Conversation は `window.location.origin` の `/api/chatappend` へ、刺しは配信元の `/save` へ戻る(どちらも相対 POST・owner 2026-07-13「宛先=セッション=server と1対1」)。人の入口は「話したいセッションが立てた窓(その repo の port)」の1つに固定される。

- 集約(:8090 や他ポートの workbench が lsof で他 repo の view を iframe 表示する層・aggregation.md)は display 専用。全 repo が並んで見えても、Conversation / 刺しの宛先は「今開いている workbench を配信するセッション」であって、選択中 repo ではない。集約窓を interaction hub と誤解すると、別 repo の workspace に送信が落ちる(症状: 送信は 200 だが自 repo の watcher が起きない・presence が waiting のまま)。
- server はセッションを越えて常駐、watcher はセッション寿命。ゆえに新セッションの2大ハマり = (a) watcher 未起動で無音失敗 (b) 別セッションの集約窓で話して別 workspace に落ちる。どちらも「送信は成功して見えるのに反応が無い」無音失敗なので、原因の切り分けが要る(watcher 生死 = `/api/watcherstatus`・落ち先 = 各 `.ivy` の `*.strikes.md` / `agent-chat.strikes.md` の mtime)。
- 対策(推奨)= SessionStart boot。セッション開始で (1) 自 repo の view server の生存確認と自動起動 (2)「単一の窓 URL」と watcher 生死の可視化 を行い、watcher DOWN なら main が「起きて畳む」の watcher を harness 追跡 bg task で張る。実装例 = lab_akatsuki_pipeline の `.ivy/session_boot.sh` + settings.local の SessionStart hook。hook は状態報告だけに徹する(hook のデタッチ起動で watcher を立てると exit=起床が沈黙するため・server 常駐 / watcher 毎回立て直しの役割分担を報せ、起こすのは main)。セッション寿命依存そのものを断つ恒久解は watcher の fold-worker 化。

## 起きて畳む

- 焼いた/更新したら、strikes ファイルが空でなくなったら exit する watcher を harness 追跡の background task で起動する。1枚だけ狙うなら repo ルートで `while [ ! -s .ivy/<genre>-<slug>.strikes.md ]; do sleep 2; done`。session の standing watcher(自 workspace の全 view を待つ)は `scripts/watch_strikes.sh` を使う ── スコープが「自 workspace 1ディレクトリ」にコードで固定されている。nohup 等で切り離すと exit が通知されず沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。恒久解は fold-worker 化(使い捨て headless worker が起床先)。
- repo 境界を越えて見張らない(絶対)。view は各 repo の server が origin で配信し、strike の write-back は相対 POST が配信元サーバに戻りそのサーバの ROOT 配下しか書けない ── view も write-back も既に repo 分離済み。wake だけは自 workspace に閉じること。HOME 横断で他 repo の strikes を列挙して見張ると、その repo の poll を横取りする(bugs/2026-07-07_cross-repo-watcher-wake.md)。集約(reference/aggregation.md)は display 専用で、この wake 分離とは独立に成立する。
- 起きたら各指摘をソースと突き合わせて畳む。訂正なら中身を直す。decision view は問いの木に答えを畳んで残す。logic/review view の指摘への返答は資料本体に足さず agent チャット面へ(実装中・O-chat-sidebar)。指摘がソース側の問題を暴いたら、コードを黙って直さず TODO に浮上させる。畳んだら該当 strikes を空に戻し、ページを上書きし、watcher を再起動する。

## 3点検証(焼き上げ確認・別ゲートにしない)

配信した上で機械確認する。どれか欠ければ poll は立たず赤バナー(poll 不能)── その状態で人に渡さない。

1. strikes 空ファイルが view の隣に実在。
2. `curl -s -o /dev/null -w '%{http_code}' 'http://localhost:<port>/file?src=.ivy/<genre>-<slug>.strikes.md'` が 200。
3. 送信ボタン(`class="send"`)が DOM に出る ── `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --virtual-time-budget=2000 --dump-dom http://localhost:<port>/<genre>-<slug>.html | grep -c 'class="send"'` が 1 以上。ボタンは配信時でなく inline script が実行時に注入するので、raw curl の grep でなく rendered-DOM(virtual-time-budget で JS を走らせる)で見る ── curl では常に 0 に見える。

## lavish 経由の poll((c) 決着 2026-07-08)

- 入口: workbench「lavish」ボタン(= GET /api/lavish?name=)か、agent が直接 `npx -y lavish-axi <view> --no-open`。以後 agent は `npx -y lavish-axi poll <view 絶対パス>` を harness 追跡の background task で張る ── strikes watcher と同じ「exit=通知」パターン。nohup 切り離し禁止も同じ理由で同じ。
- feedback の座標は CSS selector+選択文字列(data-k ではない)── 畳みは文字列主・selector 従で木のノードに対応付ける。畳んだら真実(木/TODO/decisions)を先に更新し、`poll --agent-reply "<返信>"` で返して張り直す。owner の End session 後は再 open しない(--reopen は明示依頼の時だけ)。
- lavish 配信下では gen=3 の刺し層が沈黙する(window.lavish 検知・二重層防止)。3点検証は自前層(:8090)で開く view にのみ適用 ── lavish 経由はその代わり「poll が張れていること」を検証点にする。

## presence(agent が聞いているかの可視化・2026-07-08)

- workbench 右ペイン頭のチップ = watcher の生死(/api/watcherstatus・pgrep)+ 選択中 view の lavish presence(/api/lavishpresence)。イベント駆動(選択変更・focus 復帰)── ポーリングしない。
- /api/lavishpresence は lavish の state.json を直読みして session を見つけ、SSE /events/<key> を行単位で覗き読みして最初の agent-presence を返す。POST /api/sessions は使わない ── session を勝手に立てる副作用があるため presence 確認では禁止。
- 状態の意味(lavish の computePresence): listening=agent の poll が繋がっている / working=feedback 配達済みで agent が作業中 / waiting=誰も聞いていない / ended=session 終了 / none=session 自体が無い。

## gen=4 の注記(2026-07-08 夜間 yolo v2 ── lavish 代替の自前化)
- text-range 刺し: 選択文字列の mouseup で range anchor(commonAncestor の CSS selector + start/end の {selector,path,offset})を作り、strikes 行に `- [文:<抜粋>] メモ: <note> ⟦<target JSON>⟧` で機械部を併記(parse↔serialize 対称)。畳む agent は selector/抜粋から本文の一文を特定する。
- layout 監査: 描画後(fonts.ready→rAF×2)に page/element の水平 overflow・clipped-text を検査し /api/layoutreport へ(<view>.layout.json・strikes と混ぜない=人の刺しの畳みと機械所見のレビューを分離)。error は view 上部に黄バナー。同一所見は signature で再送しない。判定器は lavish artifact-sdk.js(MIT)からの移植。
- live reload: SSE /api/viewevents が view の mtime を1秒間隔で監視し reload を押す。刺し層が受けて scroll を sessionStorage に保存→location.reload()→復元。agent が畳んだら手を触れず新版が出る。lavish 配信下(window.lavish)は gen=4 全体が沈黙するのでここには来ない。
