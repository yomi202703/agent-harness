#!/usr/bin/env python3
# lavish view-server(配信+保存)— .lavish の view を配り、view 内の逐語プロンプト
# ブロックの編集(Cmd+S)を受けて元の .md に書き戻す。
#
# 使い方: 各 repo の .lavish/serve.sh から
#   cd "$(dirname "${BASH_SOURCE[0]}")"   # cwd = .lavish(home:8076 が親 dir 名で判定する規約)
#   exec python3 ~/.claude/skills/throughline/templates/serve.py "$PORT"
#
# 口は3つだけ。集約 home(:8076) は読むだけの別物なので、書き込みをそちらに相乗りさせない。
#   GET  /(静的配信)      cwd(.lavish)の中身をそのまま配る(素の http.server と同じ)
#   GET  /file?src=<相対>   repo ルート(=.lavish の親)からの相対パスの .md を読んで返す
#                           {"content": ..., "sha": <sha256 先頭12>}
#   POST /save              {"src": <相対>, "base_sha": <読んだ時の sha>, "content": ...}
#                           ディスクの今の sha が base_sha と違えば 409(相手の変更を潰さない)。
#                           成功 = ファイル丸ごと置換(末尾改行を保証)→ {"sha": <新 sha>}
#
# 書ける範囲の制限: repo ルート配下に実在する .md のみ。新規作成しない・ルート外は拒否。
import http.server, json, hashlib, os, sys, urllib.parse

LAVISH = os.getcwd()                      # serve.sh が .lavish に cd してから exec する
ROOT = os.path.dirname(LAVISH)            # repo ルート = .lavish の親

def sha12(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]

def resolve_md(src: str):
    """repo ルート配下の実在 .md に解決できれば絶対パスを返す。だめなら None。"""
    if not src or not src.endswith(".md"):
        return None
    path = os.path.realpath(os.path.join(ROOT, src))
    if not path.startswith(os.path.realpath(ROOT) + os.sep):
        return None
    if not os.path.isfile(path):
        return None
    return path

class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # view = 編集できる真実 — ブラウザのヒューリスティックキャッシュ(Cache-Control 無し +
        # 古い Last-Modified で長時間再検証されない)が焼き直し後も旧版を出し続けるのを禁じる。
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/file":
            return super().do_GET()
        src = urllib.parse.parse_qs(parsed.query).get("src", [""])[0]
        path = resolve_md(src)
        if path is None:
            return self._json(404, {"error": "not a repo .md"})
        data = open(path, "rb").read()
        return self._json(200, {"content": data.decode("utf-8"), "sha": sha12(data)})

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/save":
            return self._json(404, {"error": "unknown endpoint"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            src, base_sha, content = req["src"], req["base_sha"], req["content"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        path = resolve_md(src)
        if path is None:
            return self._json(404, {"error": "not a repo .md"})
        current = open(path, "rb").read()
        if sha12(current) != base_sha:
            return self._json(409, {"error": "file changed on disk", "sha": sha12(current)})
        if not content.endswith("\n"):
            content += "\n"
        data = content.encode("utf-8")
        with open(path, "wb") as f:
            f.write(data)
        return self._json(200, {"sha": sha12(data)})

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8078
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler) as httpd:
        print(f"lavish serve(+save) at http://localhost:{port}/  root={ROOT}")
        httpd.serve_forever()
