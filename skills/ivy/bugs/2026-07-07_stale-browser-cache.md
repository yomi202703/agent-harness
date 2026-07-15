# bug: 焼き直しても旧版がブラウザに出続ける(ヒューリスティックキャッシュ)

日付: 2026-07-07 / 発見者: owner(konkyo-taiwa 焼き直し直後、grill ペインに旧版が表示され続けた)/ 状態: 修正済み

## 症状
- view をディスク上で焼き直したのに、ブラウザ(workbench の iframe・直開きとも)には旧版が出続ける。再スキャンや通常の再読込でも直らないことがある。
- サーバ自体は新版を配っている(curl では新版・旧UI指紋 0)── 見た目上「サーバが旧版を配っている」ように誤認する。

## 原因
- serve.py(throughline 版・ivy 版とも)が Cache-Control ヘッダを送っていなかった。
- HTTP のヒューリスティックキャッシュ: Cache-Control 無しの応答は、ブラウザが Last-Modified からの経過時間の約10%を鮮度として再検証なしにキャッシュを使う。焼き直し前のファイルが古い(例: 4日前)ほど、旧版が数時間単位でキャッシュから出続ける。
- 「view = 編集できる真実」の doctrine 下では、stale な view = 偽の真実。poll 会話の基盤として致命的(旧世代 view の bug と複合すると、直したのに直っていないように見える)。

## 修正
- 両 serve.py の Handler に end_headers オーバーライドで Cache-Control: no-store を全応答に付与(throughline/templates/serve.py・ivy/templates/ivy-serve.py)。
- :8078 / :8079 / :8090 を serve.sh で立て直し、3台とも no-store 応答を curl -sI で確認。
- 注意: 修正前にキャッシュ済みの旧エントリは no-store では追い出せない ── 各ページ1回だけ強制再読込(Cmd+Shift+R)が要る。以後は再発しない。

## 追記(owner 観測 2026-07-07)
- 修正後、Chrome で同 URL を開くと即新版・ChatGPT Atlas のみ旧版のまま = 症状はブラウザ個体のキャッシュ残りで確定(サーバ側は解決済み)。Atlas は初回の強制再読込またはキャッシュ削除で追い出す。

## 追記2(2026-07-07): Cmd+Shift+R でも効かない → URL バスターで構造免疫化
- Atlas で親ページの Cmd+Shift+R が効かなかった。原因: grill/タブの iframe は JS が後から動的生成するため、ハードリロードのキャッシュバイパスは及ばない(バイパス対象はリロード時に読まれるリソースのみ)。
- 恒久解: workbench が iframe/img を作る全箇所で URL に ?v=Date.now() を付与(bust())。URL キーが毎回変わるので、修正前の残エントリ含めどのブラウザのキャッシュにも当たらない。no-store(サーバ)+ バスター(クライアント)の二重化。
- 検証: headless で grill iframe src に ?v= 付与・:8078 から新版ロードを確認。

## 再発ガード
- serve.py は今後も「全応答 no-store」を不変条件とする(view は毎回ディスクの今を映す。性能より真実の鮮度)。
- 新しい serve 実装を書く時は、焼き直し→ブラウザ表示の E2E(curl でなくブラウザ経由)を検証に含める ── curl だけの検証はキャッシュ層を素通りして今回の症状を見逃す。
