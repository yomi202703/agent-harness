# poll — ページ駆動の刺しループと配信

view を配信し、人がページ上で刺した一言で起きて畳む機構。render/serve の権威は ivy(SKILL.md 冒頭の優先宣言)── ivy 管理下の repo は `.ivy/`/:8090、未導入 repo は `.lavish/`/serve.sh。以下 `<home>` はその view ワークスペース(`.ivy` か `.lavish`)を指す。

## 刺し(strike)の配線

- view を焼く/更新する時、`<main>` の `data-strikes` に repo ルート相対の `<home>/logic-<slug>.strikes.md` を刻み、空ファイルを同時に作る。serve 越しに開くと任意の要素をクリックで一言が書け、右下の送信で strikes ファイルに入る。逐語ブロックの Cmd+S とは別経路 ── あちらは真実の .md の編集、こちらは生成物への刺し。
- 刺しレイヤー(note-layer)は logic view 専用ではない。同じレイヤーを成果物の本番 HTML(`<home>` からの symlink で配信)にも被せられる。刺しUIは localhost 配信(http/https)時だけ起動し印刷には現れないので出荷物を汚さない。出荷・凍結する1枚には `data-strikes` を刻まない/剥がす。canonical な実装は templates/logic.html の note-layer script(刺し層の単一ソースは ivy の strike-layer.js)。

## 起きて畳む

- 焼いた/更新したら、strikes ファイルが空でなくなったら exit する background watcher を起動する。コマンドは固定: repo ルートで `while [ ! -s <home>/logic-<slug>.strikes.md ]; do sleep 2; done` を background 実行(非空= exit =起床)。
- 起きたら各刺しをソース(コード/プロンプト)と突き合わせて view に畳む。図や散文が実際と違えば直す。刺しがソース側の問題を暴いていれば view でなく chat/TODO に浮上させる(コードを黙って直さない)。畳んだら strikes を空に戻し、ページを上書きし、watcher を再起動する。chat は沈黙が既定。
- 刺しが訂正なら図・散文を直す。刺しが問いなら、答えをページ上に見える Q&A として残す(消さない)── 問いと答えの履歴がそのまま「教える散文」になり可読性スロットと同じ働きをする。chat に答えて済ませない。
- 決着(凍結)は無い ── logic view は常設。watcher はセッションの間だけ生き、残った刺しは次にこの view を触る時に冒頭で読んで先に畳む。

## 配信

- localhost に配るのは1コマンド。ivy 管理下は `sh ~/.claude/skills/ivy/.ivy/serve.sh` で :8090(ivy-serve.py が配信+保存受け)。未導入 repo は `sh .lavish/serve.sh [port]` ── serve.sh が cwd を `.lavish` に固定して templates/serve.py を呼ぶ(8077–19999 で他 repo と衝突しない番号・8076 は集約 home 専用)。手起動で cwd を誤ると repo ルートがずれ `/file` 404 で poll が立たない。serve.sh 経由を既定にする。

## 3点検証(焼き上げ確認)

配信した上で機械確認する。どれか欠ければ poll は立たず、ページ上部に赤バナー(poll 不能)が出る ── バナーが出る状態で人に渡さない。

1. strikes 空ファイルが view の隣に実在。
2. `curl -s -o /dev/null -w '%{http_code}' 'http://localhost:<port>/file?src=<home>/logic-<slug>.strikes.md'` が 200。
3. 送信ボタンが DOM に出る ── `"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --virtual-time-budget=2000 --dump-dom http://localhost:<port>/logic-<slug>.html | grep -c 'class="send"'` が 1 以上。
