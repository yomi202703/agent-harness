# 新規 repo を Ivy に載せる

各 repo の main が、最初の view を焼いて `localhost:8090` の workbench に載せる時に使う。定常運用は `aggregation.md`、genre は各 doctrine、刺し loop は `poll-mechanism.md` を開く。

## 前提

- 対象は HOME 配下 depth 4 以内の git repo。
- Ivy の workbenchが `localhost:8090` で動いている。落ちていれば Ivy の `CLAUDE.md` に従って立てる。
- 各 repo は自分の view server と watcher を所有する。

## 手順

1. repo ルートに `.ivy/` を作る。
2. `.gitignore` へ `*.seen.html`、`*.layout.json`、`attachments/`、`__pycache__/`、`.watch-snap` を追加する。view 本体の `.ivy/*.html` は人の面なので追跡する。
3. Ivy の `.ivy/serve.sh` を対象 repo の `.ivy/serve.sh` へコピーする。中身は書き換えない。
4. `aggregation.md` の台帳と `lsof -nP -iTCP -sTCP:LISTEN` を見て未使用portを選び、対象repo自身のapp portとも衝突させない。
5. `sh <repo>/.ivy/serve.sh <port>` を起動し、`curl -s localhost:8090/api/scan` に対象serverとrepoが出ることを確認する。
6. logic または review のgenreを選ぶ。logicは `templates/view-editorial.html`、会議資料は `templates/view-deck.html` をコピーする。作る前の問い木はhtmlにせず、`grill` skillで `_dev/grill/` へ出す。
7. viewを `<repo>-<genre>-<yyyymmdd>.html` と名付ける。既存live viewの名前は識別子なので変更しない。
8. `<main data-strikes="...">` をrepoルート相対のstrikes pathへ合わせ、空の `.strikes.md` を用意する。
9. `python3 ~/.claude/skills/ivy/scripts/rebake.py <view.html>` を実行して刺し層と鮮度hashを焼く。
10. `sh ~/.claude/skills/ivy/scripts/watch_strikes.sh <repo>` をharness追跡のbackground taskで起動する。引数なしはIvy自身を監視するので、別repoから使わない。
11. 開始時点でstrikesが非空なら、読む、畳む、0 byteに戻す、watcher再起動の順で処理する。
12. `poll-mechanism.md` の3点検証に従い、viewへの刺し、watcherの起床、write-backまでを一巡させる。

## 境界

- watcherは自repoだけを見る。別repoのpollを横取りしない。
- viewのwrite-backは配信元serverへ相対POSTし、そのserverのROOT配下だけを書ける。
- viewが無いrepoの生成促しで起きたら、そのrepoのTODOへ一行起票し、そのrepoのsessionが焼く。
- 一括setup APIやscaffolderを追加しない。port、genre、repo境界は各回の判断として残す。
