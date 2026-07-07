# 差分 fetch が「取得できない」── 集約 view URL の 127.0.0.1 と ページの localhost が別 origin(CORS)

症状: workbench で grill を開き「差分」を押すと「差分を取得できない(git 外か別 server)」。/api/viewdiff を curl すると 200 で正常に返る。

原因: view の URL を find_repos/scan_servers が `http://127.0.0.1:{port}/{f}` で作る一方、ページは `http://localhost:8090/`。同一マシン・同一ポートでもブラウザは 127.0.0.1 と localhost を別 origin とみなす。差分ボタンは view の origin(=127.0.0.1)へ fetch するので cross-origin となり、_json が Access-Control-Allow-Origin を返さないため fetch が拒否 → .catch に落ちて「取得できない」。iframe 埋め込みは CORS 不要なので view 表示自体は動いていて、fetch だけが死ぬので気づきにくい。

修正: _json に `Access-Control-Allow-Origin: *` を付けた(server は 127.0.0.1 束縛の localhost 限定なので * で安全)。cross-repo(別ポート)の差分取得もこれで通る。

ガード/教訓: localhost 限定でも「127.0.0.1 と localhost は別 origin」。集約系(複数ポートの view を1画面に載せる)で view の origin へ XHR/fetch する時は、URL の host を揃えるか CORS を明示する。iframe が映るから配線 OK と勘違いしない ── fetch は別経路。
