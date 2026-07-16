# /file が旧ブックマーク受け皿の 302 に食われ、刺し層が「読むだけモード」に落ちる

## 症状
刺し層(strike-layer.js)が `/file?src=...` で view/workbench 自身の HTML を読みに行くと、
200 の JSON ではなく 302(`Location: /`)が返る。刺し層はこれを「server に届かない」と誤診し、
刺しの書き込み経路を諦めて読むだけモードへ落ちる。workbench・全 view の刺しが一律に効かなくなる。

## 機構
`templates/ivy-serve.py` の `do_GET` は上から順に評価される if チェーン。旧 URL(`/<repo名>` 型の
ブックマーク)を `/` へ 302 で流す受け皿が、明示 route 群より前(if チェーンの先頭側)に置かれていた:

```python
if re.fullmatch(r"/[A-Za-z0-9._-]+", parsed.path) and "." not in parsed.path[1:]:
    self.send_response(302); ...
if parsed.path == "/api/scan": ...
...
if parsed.path == "/file": ...
```

この正規表現は「1セグメント・ドットを含まない」パスに広く一致する。`/file` はまさにこの形(`file` に
ドットが無い)なので、302 判定が先に評価されて `/file` の明示 route(下の方にある)へは一度も到達しない。
`/api/...` は `/` を含むので正規表現に一致せず無事だったが、`/file` のような単一セグメントの生きている
口は無差別に飲まれる。

## なぜ昨日出なかったか
この 302 受け皿は 2026-07-15 の repo 切替退役で追加されたが、当時 :8090 の常駐は commit 前の古い
`ivy-serve.py` を握ったままだった(server は明示的に立て直さないと新しいコードを読まない ── CLAUDE.md
記載の不変条件)。バグは commit の瞬間から存在していたが、実際にこのコードパスが動くのは server を
立て直した時だけなので、今回 templates 編集後に :8090 を再起動して初めて発火した。

## 検証漏れ
2026-07-15 の退役 commit の検証は `/` と `/workbench.html` と `/api/scan` を curl で叩いただけで、
`/file` そのものは一度も叩いていなかった。生きている口の一覧(templates/ivy-serve.py 冒頭の API 契約
コメント)を見ずに「代表的な口が 200 なら大丈夫」で済ませたのが漏れの直接原因。

## 修正
ロジックは変えず、302 判定ブロックを明示 route 群の後・静的配信 fallback(`return super().do_GET()`)
の直前へ移動した(`templates/ivy-serve.py` `do_GET`)。移した先に「明示 route の後に置く ── 先に
置くと /file 等の1セグメント口を飲む(bugs/2026-07-16)」を1行残した。POST 側は無関係のため未変更。

## 再発防止
- 生きている口の検証リストに `/file` を明示的に含める(今回は `/api/scan` だけでは検出できなかった)。
- 「1セグメント・全部拾う」型の catch-all ルートは、if チェーンの実装上、必ず明示 route 群の最後に
  置く。新しい route を足す時は「catch-all より前に居るか」を一度目視する。
- コード上の修正が commit されただけでは不変条件は満たされない。:8090 のような常駐 server を触る
  変更をした時は、その commit の中で実際に立て直して代表口を叩くところまでを検証に含める。
