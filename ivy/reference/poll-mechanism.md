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

## 起きて畳む

- 焼いた/更新したら、strikes ファイルが空でなくなったら exit する watcher を harness 追跡の background task で起動する。コマンドは固定: repo ルートで `while [ ! -s .ivy/<genre>-<slug>.strikes.md ]; do sleep 2; done`。nohup 等で切り離すと exit が通知されず沈黙する(bugs/2026-07-07_watcher-wake-silent.md)。恒久解は fold-worker 化(使い捨て headless worker が起床先)。
- 起きたら各指摘をソースと突き合わせて畳む。訂正なら中身を直す。問いならページ上に見える Q&A として残す(chat に答えて済ませない)── logic/review view は末尾の「やりとり(Q&A)」節に答えを焼き、decision view は問いの木に畳む。指摘がソース側の問題を暴いたら、コードを黙って直さず chat/TODO に浮上させる。畳んだら該当 strikes を空に戻し、ページを上書きし、watcher を再起動する。chat は沈黙が既定。

## 3点検証(焼き上げ確認・別ゲートにしない)

配信した上で機械確認する。どれか欠ければ poll は立たず赤バナー(poll 不能)── その状態で人に渡さない。

1. strikes 空ファイルが view の隣に実在。
2. `curl -s -o /dev/null -w '%{http_code}' 'http://localhost:<port>/file?src=.ivy/<genre>-<slug>.strikes.md'` が 200。
3. 送信ボタン(`class="send"`)が DOM に出る ── `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --virtual-time-budget=2000 --dump-dom http://localhost:<port>/<genre>-<slug>.html | grep -c 'class="send"'` が 1 以上。ボタンは配信時でなく inline script が実行時に注入するので、raw curl の grep でなく rendered-DOM(virtual-time-budget で JS を走らせる)で見る ── curl では常に 0 に見える。
