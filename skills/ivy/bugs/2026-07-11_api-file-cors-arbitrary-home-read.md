# /api/file の ACAO:* による cross-origin 任意 HOME ファイル読取(情報漏洩)

発見: ivy 自身を bug-hunt harness の実標的に回した dogfood(2026-07-11・hunter w5 → repro_gate=fix-confirmed → 反証専任 verifier w6=upheld)。synthetic でなく本番コードから出た本物。

## 症状
被害者が localhost:8090 の workbench を動かしている間、被害者のブラウザで開いた任意の悪性外部サイトが
`fetch('http://127.0.0.1:8090/api/file?path=/Users/victim/.ssh/id_rsa').then(r=>r.json())`
で HOME 配下の任意テキストファイル本文を読み出せた。SSH 秘密鍵・~/.aws/credentials・~/.config 等が一回のサイト訪問で外部へ漏れる。

## 根本原因
- `_json` が全 JSON 応答に無条件 `Access-Control-Allow-Origin: *` を焼いていた(ivy-serve.py:544)。SSE の `_api_viewevents` も同様。
- `/api/file`(`_api_file`)は `under_home(real)` だけを関門に HOME 配下の任意ファイルを `{"content": ...}` で返す(.ssh 等の除外なし)。
- simple GET(Origin のみ付与)は preflight を起こさないため、悪性 origin の JS が ACAO:* により応答 body を読める。
- 破れた前提: ソース行コメント「localhost 限定 server なので * で許可」。localhost bind は「被害者自身のブラウザが被害者自身の localhost に投げる」経路を防がない ── その browser が同一マシン上に居るので到達する。localhost 限定は誤った安心。これが scar の芯: 「localhost だから安全」は CORS には効かない。

## 修正
無条件 ACAO:* をやめ `Handler._send_cors()` に集約(ivy-serve.py)。リクエストの Origin を見て、ローカル面(localhost / 127.0.0.1 / ::1・任意ポート)の origin の時だけその origin を反射し `Vary: Origin` を付す。外部サイトには ACAO を一切付けない。`_local_origin()` は scheme を http/https に限定し hostname を allowlist 照合(未知/空 origin は False)。正当な集約 fetch(localhost ページ ↔ 127.0.0.1・他 view server)は保たれ、外部サイトからの読取だけを塞ぐ。

## 検証
- repro_gate.sh: fix-confirmed。未改変 base で evil origin が ACAO:* + 秘密 body を読めた(rc=1 VULNERABLE)、fix 後は ACAO None で読めない(rc=0 SAFE)かつローカル origin は保持。
- 反証専任 verifier(別 opus): upheld。mixed content 遮断・Chrome の Private Network Access preflight・simple-GET の preflight 回避を反証に試みたが、loopback は potentially-trustworthy・PNA は部分的で browser 依存・同一マシンの localhost-origin ページは端から迂回、として全て崩せず。
- 回帰テスト: tests/security_cors_file_read.py(:8199 に使い捨てサーバ・脆弱なら exit1・健全なら exit0)。重い(サーバ起動)ので .ivy/gate.sh には載せず手動走行。

## 根拠 file:line(未改変 base 8a1d781)
- ivy-serve.py:544  `_json` の無条件 ACAO:*
- ivy-serve.py:748-760  `_api_file` が under_home のみを関門に HOME 配下任意ファイルを返す
- ivy-serve.py:312-314  under_home() は HOME 配下なら true(除外なし)

## 波及注意
ivy-serve.py を編集したので canonical 運用では :8090 の立て直しが要る(fix を live に効かせるため)。他の view server(:8076-8082)も同じ ivy-serve.py を配信するので、各 repo の server も番が来たら立て直すと同じ穴が塞がる。
