#!/usr/bin/env python3
# ivy workbench server(配信+scan+ファイル閲覧+保存)— stdlib のみ、外部依存なし。
#
# 使い方: ivy/.ivy/serve.sh から
#   cd "$(dirname "$0")"   # cwd = ivy/.ivy(ROOT 判定・attachments 保存先の規約)
#   exec python3 ~/.claude/skills/ivy/templates/ivy-serve.py "$PORT"
#
# 口(契約)── ここが一次記述。増減したらこの一覧を必ず更新する。
#   GET  /, /workbench.html    workbench.html を毎リクエスト読んで返す(キャッシュしない・
#                               刺し層マーカーを strike-layer.js で配信時展開)
#   GET  /api/scan              稼働中の localhost view server(.lavish/.ivy)を lsof で走査して集約
#                               (各 view に gen_ok = 刺し層が canonical と同世代か)
#   GET  /api/repos             HOME 配下 depth<=4 の repo(.git/.lavish/.ivy 持ち)と各 view の台帳
#                               (各 view に gen_ok 同上)
#   GET  /api/ls?path=<abs>     HOME 配下のディレクトリ一覧(隠しは .lavish/.ivy/.claude のみ表示)
#   GET  /api/file?path=<abs>   HOME 配下のテキストファイルを読む({"content": ...}、2MB 上限)
#   GET  /raw?path=<abs>        HOME 配下のファイルを生バイトで返す(画像等の静的配信)
#   GET  /api/viewdiff?name=    この server の view と <name>.seen.html(前回見た版)の diff
#   GET  /api/viewseen?name=    .seen.html を今の版へ更新(=既読。GET なのは preflight 回避)
#   GET  /api/lavish?name=      この server の view を lavish-axi session として立て URL を返す
#                               ((c) 決着 2026-07-08 ── 1枚の view の刺し loop を外部 MIT CLI に委ねる口)
#   POST /api/open              HOME 配下の実在パスを macOS の `open` コマンドに渡す
#   POST /api/upload             base64 添付を .ivy/attachments/ に保存し rel/url を返す
#   POST /api/chatappend         agent-chat.md へ追記のみ(read-modify-write 禁止)
#   GET  /file?src=<相対>       ROOT(=ivy skill dir)配下の実在 .md を読む {"content", "sha"}
#   POST /save                   同上の保存。sha256 先頭12桁の楽観ロック(古ければ 409)
#   その他の GET/POST             super().do_GET()(cwd からの静的配信)/ 404
#
# ROOT = ivy skill dir(.ivy の親)。HOME = os.path.expanduser("~")。
# 書ける範囲の制限: /save は ROOT 配下に実在する .md のみ。新規作成しない・ROOT 外は拒否。
import http.server, json, hashlib, os, sys, urllib.parse
import subprocess, re, base64, time, mimetypes, difflib, shutil, html as htmllib

# /api/repos の走査は重いので短期キャッシュ(再スキャンボタンの連打に耐える程度)
_REPO_CACHE = {"at": 0.0, "repos": None}

ROOT = os.path.dirname(os.getcwd())        # serve.sh が .ivy に cd してから exec する
HOME = os.path.expanduser("~")
HOME_REAL = os.path.realpath(HOME)
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8090

# 刺し層の canonical 単一ソース(ivy/templates/strike-layer.js)。
# workbench.html には手写しコピーせず、配信時にここから展開する。
CANON = os.path.expanduser("~/.claude/skills/ivy/templates/strike-layer.js")

def sha12(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()[:12]

def current_gen():
    """CANON 冒頭の gen=N を読む。読めない/見つからなければ None。"""
    try:
        with open(CANON, "r", encoding="utf-8") as f:
            head = f.read(1024)
    except OSError:
        return None
    m = re.search(r"gen=(\d+)", head)
    return int(m.group(1)) if m else None

def view_gen_ok(path):
    """view html 冒頭 16KB のマーカー gen が canonical と一致するか。
    canonical の gen が読めない時は fail-open で True。"""
    gen = current_gen()
    if gen is None:
        return True
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            head = f.read(16 * 1024)
    except OSError:
        return False
    m = re.search(r"ivy:strike-layer gen=(\d+)", head)
    if not m:
        return False
    return int(m.group(1)) == gen

def resolve_md(src: str):
    """ROOT 配下の実在 .md に解決できれば絶対パスを返す。だめなら None。"""
    if not src or not src.endswith(".md"):
        return None
    path = os.path.realpath(os.path.join(ROOT, src))
    if not path.startswith(os.path.realpath(ROOT) + os.sep):
        return None
    if not os.path.isfile(path):
        return None
    return path

def under_home(real: str) -> bool:
    """realpath 済みパスが HOME 配下(HOME 自身も含む)かどうか。"""
    return real == HOME_REAL or real.startswith(HOME_REAL + os.sep)

def listening_ports():
    """`lsof -nP -iTCP -sTCP:LISTEN` の各行から {port: pid} を作る(同一ポート初出優先)。"""
    out = {}
    try:
        res = subprocess.run(["lsof", "-nP", "-iTCP", "-sTCP:LISTEN"],
                             capture_output=True, text=True, timeout=3)
    except Exception:
        return out
    for line in res.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 9:
            continue
        pid, name = parts[1], parts[8]
        m = re.search(r":(\d+)$", name)
        if not m:
            continue
        out.setdefault(int(m.group(1)), pid)
    return out

def pid_cwd(pid):
    try:
        res = subprocess.run(["lsof", "-a", "-p", str(pid), "-d", "cwd", "-Fn"],
                             capture_output=True, text=True, timeout=3)
        for line in res.stdout.splitlines():
            if line.startswith("n"):
                return line[1:]
    except Exception:
        pass
    return None

def scan_servers():
    """今立っている .lavish/.ivy の view server を集める(自分自身と home:8076 は除外)。"""
    servers = []
    for port, pid in sorted(listening_ports().items()):
        if port < 8077 or port > 19999:
            continue
        if port == 8076 or port == PORT:
            continue
        cwd = pid_cwd(pid)
        if not cwd or os.path.basename(cwd) not in (".lavish", ".ivy"):
            continue
        proj = os.path.basename(os.path.dirname(cwd))
        try:
            views = sorted(f for f in os.listdir(cwd) if f.endswith(".html") and not f.endswith(".seen.html"))
        except Exception:
            views = []
        servers.append({
            "port": port, "proj": proj, "cwd": cwd,
            "views": [{"name": f, "url": f"http://127.0.0.1:{port}/{f}",
                       "gen_ok": view_gen_ok(os.path.join(cwd, f))} for f in views],
        })
    # 自分自身(.ivy)も1つの view server として含める(workbench.html 自身は view でないので除く)
    try:
        own = sorted(f for f in os.listdir(os.getcwd())
                     if f.endswith(".html") and f != "workbench.html" and not f.endswith(".seen.html"))
    except Exception:
        own = []
    servers.append({
        "port": PORT, "proj": os.path.basename(ROOT), "cwd": os.getcwd(),
        "views": [{"name": f, "url": f"http://127.0.0.1:{PORT}/{f}",
                   "gen_ok": view_gen_ok(os.path.join(os.getcwd(), f))} for f in own],
    })
    servers.sort(key=lambda s: s["port"])
    return servers

_PRUNE = {"Library", "node_modules", ".Trash", ".cache", ".npm", ".cargo",
          "venv", ".venv", "__pycache__", "Applications", "Movies", "Music", "Pictures"}

def find_repos():
    """HOME 配下 depth<=5 で project(.git を持つ dir、または .lavish/.ivy の親)を集める。
    repo の中の入れ子 project(例: skills repo 内の ivy/.ivy)も拾うため、
    marker を見つけても走査は止めない。隠し dir へは .claude だけ潜る。60秒キャッシュ。"""
    now = time.time()
    if _REPO_CACHE["repos"] is not None and now - _REPO_CACHE["at"] < 60:
        return _REPO_CACHE["repos"]
    live_by_cwd = {}
    for s in scan_servers():
        live_by_cwd[os.path.realpath(s["cwd"])] = s["port"]
    project_paths = []
    base_depth = HOME_REAL.rstrip(os.sep).count(os.sep)
    for dirpath, dirnames, _ in os.walk(HOME_REAL):
        depth = dirpath.rstrip(os.sep).count(os.sep) - base_depth
        if dirpath != HOME_REAL and ({".git", ".lavish", ".ivy"} & set(dirnames)):
            project_paths.append(dirpath)
        if depth >= 5:
            dirnames[:] = []
            continue
        dirnames[:] = [d for d in dirnames
                       if d not in _PRUNE and (not d.startswith(".") or d == ".claude")]
    found = []
    for dirpath in project_paths:
        views = []
        for d in (".lavish", ".ivy"):
            vd = os.path.join(dirpath, d)
            if os.path.isdir(vd):
                port = live_by_cwd.get(os.path.realpath(vd))
                try:
                    names = sorted(f for f in os.listdir(vd) if f.endswith(".html") and not f.endswith(".seen.html"))
                except Exception:
                    names = []
                for f in names:
                    views.append({"name": f, "dir": d,
                                  "url": f"http://127.0.0.1:{port}/{f}" if port else None,
                                  "gen_ok": view_gen_ok(os.path.join(vd, f))})
        found.append({"name": os.path.basename(dirpath), "path": dirpath, "views": views})
    found.sort(key=lambda r: (-len(r["views"]), r["name"]))
    _REPO_CACHE["at"], _REPO_CACHE["repos"] = now, found
    return found

# ── view の差分(前回見た版と今で何が変わったか)──
# 基準は commit ではなく「前回あなたが見た版」= <name>.seen.html のスナップショット(人のペース)。
# commit を基準にしない理由: ivy の規約は「成果物更新のたび commit」なので commit は細かすぎ、
# 「前回見た時からの変化」と噛み合わない(owner 指摘 2026-07-07)。
def _seen_path(view_path):
    return view_path[:-5] + ".seen.html" if view_path.endswith(".html") else view_path + ".seen"

def _striptags(s):
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"\s+", " ", htmllib.unescape(s)).strip()

def _view_nodes(t):
    out = {}
    for m in re.finditer(r'data-k="([^"]+)">\s*<div class="q">(.*?)</div>', t, re.S):
        out[m.group(1)] = _striptags(m.group(2))
    return out

def view_node_diff(a, b):
    ma, mb = _view_nodes(a), _view_nodes(b)
    if not ma and not mb:                       # data-k を持たない view は行 diff にフォールバック
        lines = [l for l in difflib.unified_diff(a.splitlines(), b.splitlines(), n=1, lineterm="")
                 if l and l[0] in "+-" and not l.startswith(("+++", "---"))]
        return {"mode": "line", "lines": lines[:400]}
    added = [{"key": k, "text": mb[k]} for k in mb if k not in ma]
    removed = [{"key": k, "text": ma[k]} for k in ma if k not in mb]
    changed = [{"key": k, "before": ma[k], "after": mb[k]} for k in ma if k in mb and ma[k] != mb[k]]
    return {"mode": "node", "added": added, "removed": removed, "changed": changed}


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        # view = 編集できる真実 — ブラウザのヒューリスティックキャッシュで旧版が出続けるのを禁じる
        # (キャッシュ無効化 ── 全応答に no-store)。
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")  # 集約 view は 127.0.0.1、ページは localhost ── 同 host でも別 origin。localhost 限定 server なので * で許可。
        self.end_headers()
        self.wfile.write(body)

    def _serve_workbench(self):
        wb_path = os.path.expanduser("~/.claude/skills/ivy/templates/workbench.html")
        try:
            with open(wb_path, "rb") as f:
                data = f.read()
        except OSError:
            return self._json(404, {"error": "workbench.html not found"})
        try:
            with open(CANON, "r", encoding="utf-8") as f:
                canon_js = f.read()
        except OSError:
            canon_js = None
        if canon_js is not None:
            gen = current_gen()
            html = data.decode("utf-8")
            replacement = ("<!-- ivy:strike-layer gen=%s -->\n<script>\n%s</script>\n<!-- /ivy:strike-layer -->"
                            % (gen, canon_js))
            html = re.sub(r"<!-- ivy:strike-layer[^>]*-->.*?<!-- /ivy:strike-layer -->",
                          lambda _: replacement, html, flags=re.S)
            data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _api_ls(self, qs):
        vals = qs.get("path")
        path = vals[0] if vals else HOME
        real = os.path.realpath(path)
        if not under_home(real):
            return self._json(404, {"error": "not under HOME"})
        if not os.path.isdir(real):
            return self._json(400, {"error": "not a directory"})
        try:
            names = os.listdir(real)
        except PermissionError:
            return self._json(200, {"path": real, "entries": []})
        entries = []
        for name in names:
            if name.startswith(".") and name not in (".lavish", ".ivy", ".claude"):
                continue
            entries.append({"name": name, "dir": os.path.isdir(os.path.join(real, name))})
        entries.sort(key=lambda e: (not e["dir"], e["name"]))
        return self._json(200, {"path": real, "entries": entries})

    def _api_file(self, qs):
        vals = qs.get("path")
        path = vals[0] if vals else ""
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.isfile(real)):
            return self._json(404, {"error": "not a HOME file"})
        size = os.path.getsize(real)
        if size > 2 * 1024 * 1024:
            return self._json(413, {"error": "too large"})
        with open(real, "rb") as f:
            data = f.read()
        return self._json(200, {"path": real, "size": size,
                                "content": data.decode("utf-8", errors="replace")})

    def _raw(self, qs):
        vals = qs.get("path")
        path = vals[0] if vals else ""
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.isfile(real)):
            return self._json(404, {"error": "not a HOME file"})
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        with open(real, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path in ("/", "/workbench.html"):
            return self._serve_workbench()
        if parsed.path == "/api/scan":
            return self._json(200, {"servers": scan_servers()})
        if parsed.path == "/api/repos":
            return self._json(200, {"repos": find_repos()})
        if parsed.path == "/api/ls":
            return self._api_ls(qs)
        if parsed.path == "/api/file":
            return self._api_file(qs)
        if parsed.path == "/raw":
            return self._raw(qs)
        if parsed.path == "/api/viewdiff":
            return self._viewdiff(qs)
        if parsed.path == "/api/viewseen":
            return self._viewseen(qs)
        if parsed.path == "/api/lavish":
            return self._api_lavish(qs)
        if parsed.path == "/file":
            src = qs.get("src", [""])[0]
            path = resolve_md(src)
            if path is None:
                return self._json(404, {"error": "not a repo .md"})
            data = open(path, "rb").read()
            return self._json(200, {"content": data.decode("utf-8"), "sha": sha12(data)})
        return super().do_GET()

    def _view_path(self, raw_name):
        name = os.path.basename(raw_name)
        if not name.endswith(".html"):
            return None
        path = os.path.join(os.getcwd(), name)      # cwd = .ivy ── この server が配信する view
        return path if os.path.isfile(path) else None

    def _viewdiff(self, qs):
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        cur = open(path, encoding="utf-8").read()
        seen = _seen_path(path)
        if not os.path.isfile(seen):                # 初回 ── 基準を今に固定して次から差分を出す
            open(seen, "w", encoding="utf-8").write(cur)
            return self._json(200, {"first": True,
                "msg": "基準を今の版にした。以後この資料が変わると、ここに差分が出る。「既読にする」でいつでも基準を今へ更新できる。"})
        prev = open(seen, encoding="utf-8").read()
        return self._json(200, view_node_diff(prev, cur))

    def _viewseen(self, qs):                        # 基準を今の版へ更新(= 既読)。GET で preflight を避ける。
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        open(_seen_path(path), "w", encoding="utf-8").write(open(path, encoding="utf-8").read())
        return self._json(200, {"ok": True})

    def _api_lavish(self, qs):
        # (c) 決着 2026-07-08: 1枚の view の刺し loop を lavish-axi(外部 MIT CLI)に委ねる口。
        # workbench はこの URL を右ペインに iframe で載せる(殻=自前 / loop=lavish の分界・pilot 実測1/3)。
        # 注記が agent に届くには agent 側が `npx -y lavish-axi poll <view>` を張っている必要がある(poll-mechanism.md)。
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        npx = "npx" if shutil.which("npx") else "/opt/homebrew/bin/npx"
        if not shutil.which(npx) and not os.path.isfile(npx):
            return self._json(501, {"error": "npx が見つからない(node 未導入)── lavish 口は使えない"})
        try:
            out = subprocess.run([npx, "-y", "lavish-axi", path, "--no-open"],
                                 capture_output=True, text=True, timeout=120).stdout
        except subprocess.TimeoutExpired:
            return self._json(504, {"error": "lavish-axi が応答しない(timeout)"})
        m = re.search(r'url:\s*"?(http://[^\s"]+)', out)
        if not m:
            return self._json(502, {"error": "lavish-axi から session url を読めない", "out": out[-400:]})
        return self._json(200, {"url": m.group(1)})

    def _api_open(self, length):
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            path = req["path"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.exists(real)):
            return self._json(404, {"error": "not a HOME path"})
        try:
            subprocess.run(["open", real], timeout=5, check=True)
        except Exception:
            return self._json(500, {"error": "open failed"})
        return self._json(200, {"ok": True})

    def _api_upload(self, length):
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            name, data_b64 = req["name"], req["data_b64"]
            data = base64.b64decode(data_b64)
        except Exception:
            return self._json(400, {"error": "bad request body"})
        if len(data) > 20 * 1024 * 1024:
            return self._json(413, {"error": "too large"})
        safe = os.path.basename(name).replace(os.sep, "").replace("..", "") or "file"
        fname = f"{int(time.time())}-{safe}"
        attach_dir = os.path.join(os.getcwd(), "attachments")
        os.makedirs(attach_dir, exist_ok=True)
        with open(os.path.join(attach_dir, fname), "wb") as f:
            f.write(data)
        return self._json(200, {"rel": f".ivy/attachments/{fname}", "url": f"/attachments/{fname}"})

    def _chatappend(self, length):
        # チャットログは追記のみ(read-modify-write は競合で取りこぼす)。役は2値固定・ROOT の .md だけ。
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            src, role, text = req["src"], req["role"], req["text"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        path = resolve_md(src)
        if path is None:
            return self._json(404, {"error": "not a repo .md"})
        role = "agent" if role == "agent" else "you"
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {role}\n{text.rstrip()}\n")
        return self._json(200, {"ok": True})

    def _save(self, length):
        try:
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

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0"))
        if path == "/save":
            return self._save(length)
        if path == "/api/chatappend":
            return self._chatappend(length)
        if path == "/api/open":
            return self._api_open(length)
        if path == "/api/upload":
            return self._api_upload(length)
        return self._json(404, {"error": "unknown endpoint"})

if __name__ == "__main__":
    with http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler) as httpd:
        print(f"ivy workbench serve at http://localhost:{PORT}/  root={ROOT}")
        httpd.serve_forever()
