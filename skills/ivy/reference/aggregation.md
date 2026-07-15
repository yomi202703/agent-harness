# 全 repo の view server を集約する

各repoが自分のserverでviewを配信し、Ivyが稼働中のserverを発見してworkbenchへ載せる。Ivy自身のviewは `localhost:8090` が配信する。

## スコープ

- poll面: html viewの `/file` と `/save` は配信serverのROOTに固定する。logic/review viewを刺して送信するrepoは、自分のview serverを持つ。
- IDE編集面: `/api/savefile`、`/api/file`、`/api/ls` はHOME配下を扱う。markdownの問い木やTODOはこの面で直接編集できる。

## 発見

- `/api/scan` はlsofでlocalhostのLISTEN portを走査し、各serverのcwdからrepoとviewを拾う。
- `/api/repos` はHOME配下depth 4以内の `.git` または `.ivy` を持つrepoを台帳化する。
- view directoryの名前に依存せず、実際にLISTENしているserverを採る。

## port

- `8090`: Ivy本体。
- `8077`以降: 各repoのview server。別view serverと対象repo自身のapp portの両方を避ける。
- 現行の割当: `8077` agentic-engineering、`8078` lab_akatsuki_pipeline、`8080` consult-cockpit、`8082` teardown。
- `8079` はconsult-cockpit本体用として避ける。未使用番号を採る前に `lsof -nP -iTCP -sTCP:LISTEN` で実測する。

## view

- `/api/scan` は各viewへ `gen_ok` を付ける。埋め込みマーカーのgenerationが `templates/strike-layer.js` のcanonical generationと一致すればcurrentと判定する。
- 選択中repoのlive logic/review viewを中央タブで開く。
