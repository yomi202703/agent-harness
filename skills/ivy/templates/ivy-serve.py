#!/usr/bin/env python3
# ivy workbench server(配信+scan+ファイル閲覧+保存)— stdlib のみ、外部依存なし。
#
# 使い方: ivy/.ivy/serve.sh から
#   cd "$(dirname "$0")"   # cwd = ivy/.ivy(ROOT 判定・attachments 保存先の規約)
#   exec python3 ~/.claude/skills/ivy/templates/ivy-serve.py "$PORT"
#
# 口(契約)── ここが一次記述。増減したらこの一覧を必ず更新する。
#   GET  /                     workbench(scope 無し)── 素の / は ~ ホーム全体を開く(owner 2026-07-14
#                               「素の localhost:8090 は ivymee 自体=home」)。旧 index は退役(2026-07-13)。
#   GET  /<repo名>              その repo を既定に開いた workbench(IVY_SCOPE 焼き込み)。select での切替は
#                               有効(2026-07-13 で repo 固定を解除)で、切替は URL に追従する(client
#                               reflectRepoUrl・owner 2026-07-14「URL を開く repo と同じに」)。
#   GET  /workbench.html        従来の全 repo workbench を毎リクエスト読んで返す(キャッシュしない)。
#                               canonical 単一ソースをマーカーへ配信時展開する:
#                               <!-- ivy:strike-layer --> = strike-layer.js(刺し層)
#                               <!-- ivy:monaco-loader --> = monaco-loader.js(window.IvyMonaco)
#                               <!-- ivy:ivy-term --> = ivy-term.js(window.IvyTerm)
#   GET  /api/scan              稼働中の localhost view server(.lavish/.ivy)を lsof で走査して集約
#                               (各 view に gen_ok = 刺し層が canonical と同世代か)
#   GET  /api/repos             HOME 配下 depth<=4 の repo(.git/.lavish/.ivy 持ち)と各 view の台帳
#                               (各 view に gen_ok 同上)
#   GET  /api/ls?path=<abs>[&root=<abs>][&showhidden=1]  HOME 配下のディレクトリ一覧。隠しファイルも
#                               全部出す(OS の隠し属性では隠さない)。<root>/.ivyignore に一致する物だけ
#                               落とす ── root 省略時は path 自身を根とみなす。showhidden=1 で隠した物も
#                               返し {"hidden":true} を付ける(左サイドバーの選択モード用)。
#   GET  /api/ivyignore?root=<abs>       <root>/.ivyignore の中身 {"root","path","content"}(無ければ "")
#   POST /api/ivyignore         {root, content}=全文置換 / {root, hide:[abs], unhide:[abs]}=最小編集。
#                               hide/unhide は UI が書いた "/rel" 行だけを足す/消す ── 人が手で書いた
#                               パターン(*.log 等)や注釈には触らない(人の記述を UI が壊さない)。
#   GET  /api/file?path=<abs>   HOME 配下のテキストファイルを読む({"content","sha"}、2MB 上限)
#   GET  /api/treeevents?path=<dir>  SSE: その dir 直下の署名(name+mtime+size)を1s poll し変化で
#                               `event: change` を押す(Files ツリーのライブ反映・_api_viewevents の dir 版)
#   GET  /api/search?q=&scope=  scope(既定 HOME・HOME 配下のみ)配下の「ファイル名」検索(⌘P 相当)。
#                               部分一致 + サブシーケンス一致を順位つきで [{path,name,rel,score}]。
#                               正規表現としては解釈しない。上限200件・壁時計3秒(超過は truncated:true
#                               で partial を返す ── 空にしない)。中身の検索は端末で rg を打つ
#                               (owner 裁定 2026-07-15 ── 旧全文 grep は HOME 既定で必ず 8s timeout し
#                               ゼロ件を返していた)
#   GET  /api/pickfolder?start= macOS native の folder 選択(osascript choose folder)を出し、選んだ
#                               POSIX path を返す({"path"} / cancel は {"cancelled":true})
#   GET  /raw?path=<abs>        HOME 配下のファイルを生バイトで返す(画像等の静的配信)
#   GET  /vendor/monaco/<rest>  vendored Monaco(SKILL_DIR/vendor/monaco)の静的配信。no-build の
#                               AMD loader がここから editor 本体+worker を fetch する
#                               (traversal ガードつき・資産不在なら 404 で呼び側が fallback)
#   GET  /vendor/xterm/<rest>   vendored xterm.js(SKILL_DIR/vendor/xterm)の静的配信。in-page 端末の
#                               <script> が xterm.js / addon-fit.js / addon-webgl.js /
#                               addon-unicode11.js / xterm.css を fetch
#   GET  /api/viewdiff?name=    この server の view と <name>.seen.html(前回見た版)の diff
#   GET  /api/viewseen?name=    .seen.html を今の版へ更新(=既読。GET なのは preflight 回避)
#   GET  /api/lavish?name=      この server の view を lavish-axi session として立て URL を返す
#                               ((c) 決着 2026-07-08 ── 1枚の view の刺し loop を外部 MIT CLI に委ねる口。
#                               :4387 直 POST を先に試し、落ちていれば npx spawn にフォールバック)
#   GET  /api/lavishpresence?name=  その view の lavish session の agent presence を SSE 覗き読みで返す
#                               ({"presence": listening|working|waiting|ended|none} ── CORS 回避のプロキシ)
#   GET  /api/watcherstatus     strikes watcher(watch_strikes.sh)が生きているか {"alive": bool}
#   GET  /api/termws?name=<slug>&token=<t> WebSocket 端末。in-page xterm.js(VS Code/Cursor 設計)へ PTY を配る。
#                               認証(必須): loopback + 厳密 Origin/Host(localhost|127.0.0.1:PORT)+ 起動 token
#                               (window.__IVY_WS_TOKEN・欠落 Origin は 403)。端末は de-tmux 一本
#                               (in-process PTY registry = templates/terminal.py)。
#                               0.29→~70 MB/s。wire = offset frame [>Q startOffset][payload] + client
#                               hello/ack(render credit)+ reset/exit 制御。中身は素の login shell だけ ──
#                               claude は owner が自分で打つ(2026-07-15)。完了 glow は client が xterm の
#                               onBell で拾う(server 側の配線は無い)。
#   GET  /api/xlsx?path=<abs>   .xlsx を表 JSON に(scripts/xlsx_to_json.py・stdlib パース・値のみ)
#   GET  /api/xlsxpdf?path=<abs>[&mode=check]  .xlsx を LibreOffice で PDF 化して返す(キャッシュつき。
#                               変換前に print 設定を矯正〔グリッド線+行列ヘッダ+幅フィット・force_print_layout〕
#                               → 印刷レイアウト由来の崩れを消し実エンジンの忠実度を残す。
#                               check は JSON {ok} だけ。soffice 不在/失敗 → 5xx で表描画に fallback)
#   GET  /api/xlsximg?path=<abs>[&page=<k>]  上の矯正 PDF を poppler で PNG 化(見た目モードの主経路)。
#                               引数なし=JSON {ok,pages}、page=k=そのページの PNG。<img width:100%> で
#                               ペイン幅へ確実同期(viewer の fit 依存を排す)。poppler 不在 → 501 で iframe に fallback
#   POST /api/open              {path,reveal?} HOME 配下の実在パスを `open`(reveal で `open -R`=Finder 表示)へ
#   GET  /api/gitstatus?scope=  scope(repo 絶対パス)配下の git status --porcelain を {絶対パス: code} で返す
#                               (Files ツリーの git 装飾用・非 repo/git 不在は空 {} で劣化)
#   GET  /api/filelog?path=     そのファイルの git 履歴 [{hash,short,date,subject}] 最大40(Timeline・非 repo は空)
#   GET  /api/outline?path=     言語別 regex でシンボル [{name,kind,line,indent}](Outline・Phase6a 軽量・非対応 ext は空)
#   GET  /api/lint?path=        構文チェック(py_compile/node --check/json.tool/bash -n)を [{line,col,msg}](Problems・保存時)
#   POST /api/upload             base64 添付を .ivy/attachments/ に保存し rel/url/abs(絶対パス)を返す
#   POST /api/import             {destDir,name,data_b64} OS からツリーへ drop したファイルを destDir へ書く
#                               (HOME 配下・20MB 上限・同名は " N" で回避)
#   POST /api/savefile           {path,base_sha,content} サイドバーで開いたテキストファイル
#                               (.md でもコードでも)を上書き保存。書ける範囲 = HOME 全体
#                               (owner 2026-07-13「~ 全体を1 workspace に」で repo scope 限定を撤廃)。
#                               sha12 楽観ロック(古ければ 409)。新規作成しない・2MB 上限は 413。
#                               scope パラメタは後方互換で受けるが無視
#   POST /api/trash              {paths:[...]} 選択を macOS ゴミ箱(~/.Trash)へ移動(復元可・直接 mv)。
#                               HOME 配下の実在パスのみ・HOME 自体は不可・permanent rm はしない
#   POST /api/delete             {paths:[...]} 完全削除(ゴミ箱を経ず不可逆・client で強確認)。HOME 配下のみ
#   POST /api/rename             {path,newName} リネーム。newName にスラッシュ可(親 dir 基準の相対パス=別 dir へ
#                               移動・移動先 dir は実在必須)。HOME 配下・同名は 409
#   POST /api/move               {src,destDir} src を destDir 直下へ basename 保って移動(drag&drop・cut/paste)。
#                               HOME 配下・自分/子孫へは不可・同名は 409
#   POST /api/copy               {src,destDir,name?} src を destDir 直下へコピー(⌘C⌘V・複製。dir は再帰)。同名は 409
#   POST /api/newentry           {dir,name,kind:file|dir} 空ファイル/フォルダを新規作成(同名は 409)
#   POST /api/chatappend         agent-chat.md へ追記のみ(read-modify-write 禁止)
#   POST /api/chatclear          {src} .chat.md を .chat.archive.md へ退避して空に(履歴は消さない)
#   GET  /file?src=<相対>       ROOT(=ivy skill dir)配下の実在 .md を読む {"content", "sha"}
#   POST /save                   同上の保存。sha256 先頭12桁の楽観ロック(古ければ 409)。
#   その他の GET/POST             super().do_GET()(cwd からの静的配信)/ 404
#
# ROOT = ivy skill dir(.ivy の親)。HOME = os.path.expanduser("~")。
# 書ける範囲の制限: /save は ROOT 配下に実在する .md のみ。/api/savefile は HOME 全体の実在テキスト
# ファイル(.md でもコードでも・owner 2026-07-13 で repo scope 撤廃)。どちらも新規作成しない。
import http.server, json, hashlib, os, sys, urllib.parse, urllib.request
import subprocess, re, base64, time, mimetypes, difflib, shutil, socket, glob, zipfile, signal, html as htmllib
import threading, struct                                # WS フレームの組み立て(PTY 本体は terminal.py)
import secrets, hmac, atexit                            # 端末の token 認証 + shutdown
import fnmatch                                          # .ivyignore の glob 照合

# /api/repos の走査は重いので短期キャッシュ(再スキャンボタンの連打に耐える程度)
_REPO_CACHE = {"at": 0.0, "repos": None}

# cwd を .ivy に固定 ── serve.sh は `cd .ivy` してから exec するが、どの cwd から起動しても正しく
# 動くよう server 自身でも __file__ から .ivy を解決して chdir する(serve.sh 相当を内蔵)。これが無いと
# 別 cwd(例: skill dir から直に python3 templates/ivy-serve.py)で起動した時、ROOT=dirname(cwd) が
# 1段ずれ、resolve_md が /file?src=<相対 .md> を 404 にする(静的配信は cwd 相対なので 200 のまま=
# 「HTML は出るが strikes が読めない」の分かりにくい壊れ方になる)。self-chdir でこの起動事故を封じる。
_IVY_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".ivy")
try:
    if os.path.isdir(_IVY_DIR):
        os.chdir(_IVY_DIR)
except Exception:
    pass
ROOT = os.path.dirname(os.getcwd())        # cwd=.ivy(上で固定)→ ROOT = ivy skill dir
HOME = os.path.expanduser("~")
HOME_REAL = os.path.realpath(HOME)
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8090

# 刺し層の canonical 単一ソース(ivy/templates/strike-layer.js)。
# workbench.html には手写しコピーせず、配信時にここから展開する。
# パスは __file__ 相対 ── canonical 起動(serve.sh)では従来どおり skill 本体、
# worktree の ivy-serve.py を直接立てればその worktree の templates が配信される(変種の A/B 検証用)。
TPL_DIR = os.path.dirname(os.path.abspath(__file__))
SKILL_DIR = os.path.dirname(TPL_DIR)
CANON = os.path.join(TPL_DIR, "strike-layer.js")
# 完了 glow は server 側の配線を持たない(2026-07-15)── 端末が鳴らすベル(BEL)を client の xterm が
# onBell で拾ってタブを光らせる。旧配線(claude を --settings 付きで起動 → hook が state file → /api/termstate
# を poll)は ivy 自身が claude の起動を所有する時しか効かず、端末の素シェル化で全滅した。ベルは誰がどう
# 起動したかに依存しない(decisions 2026-07-15「完了 glow は端末ベルで拾う」)。

# ── de-tmux 端末(in-process PTY registry・templates/terminal.py)──────────────
# 端末は tmux attach(0.29 MB/s の隘路)を退役し、この module が PTY を直に持つ(ring + render-ACK +
# generation fence・plan detmux-terminal)。経路は1本
# (ivy に tmux/ttyd への依存は無い)。
sys.path.insert(0, TPL_DIR)
from terminal import TerminalManager                    # noqa: E402
TERM_MANAGER = TerminalManager()
# 子プロセス終了 → 現 attachment へ {"t":"exit"} を届けるための name→raw_send 台帳(接続ごとに張替)。
TERM_CONTROL = {}
TERM_CONTROL_LOCK = threading.Lock()

def _term_on_exit(name, code):
    with TERM_CONTROL_LOCK:
        cb = TERM_CONTROL.get(name)
    if cb:
        try:
            cb(json.dumps({"t": "exit", "code": code}).encode(), 0x1)
        except Exception:
            pass

WS_TOKEN = secrets.token_urlsafe(32)
EXPECTED_ORIGINS = {f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"}
EXPECTED_HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}

# lavish-axi の既定ポート(LAVISH_AXI_PORT 既定 4387・解析 = _dev/shell-analysis-2026-07-08.md)
LAVISH_PORT = int(os.environ.get("LAVISH_AXI_PORT", "4387"))
def port_listening(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.2)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()


_WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"

def ws_accept(key):
    return base64.b64encode(hashlib.sha1((key + _WS_GUID).encode()).digest()).decode()

def ws_frame(payload, opcode=0x2):
    """server→client フレーム(マスク無し)。opcode 0x2=binary(PTY バイト列)/0x8=close/0xA=pong。"""
    b = bytearray([0x80 | opcode])
    n = len(payload)
    if n < 126:
        b.append(n)
    elif n < 65536:
        b.append(126); b += struct.pack(">H", n)
    else:
        b.append(127); b += struct.pack(">Q", n)
    b += payload
    return bytes(b)

def ws_read_frame(rfile):
    """client→server フレームを1つ読む。(opcode, payload) か、EOF で None。client 側は必ずマスク。"""
    h = rfile.read(2)
    if len(h) < 2:
        return None
    b1 = h[1]
    opcode = h[0] & 0x0f
    ln = b1 & 0x7f
    if ln == 126:
        ext = rfile.read(2)
        if len(ext) < 2:
            return None
        ln = struct.unpack(">H", ext)[0]
    elif ln == 127:
        ext = rfile.read(8)
        if len(ext) < 8:
            return None
        ln = struct.unpack(">Q", ext)[0]
    mask = rfile.read(4) if (b1 & 0x80) else b"\x00\x00\x00\x00"
    data = rfile.read(ln) if ln else b""
    if len(data) < ln:
        return None
    if b1 & 0x80:
        data = bytes(data[i] ^ mask[i & 3] for i in range(ln))
    return opcode, data

def reap_under_cwd(path):
    """path 配下に cwd を張ったまま生き残る process を SIGTERM する。worktree 削除の前に呼ぶ
    ── worker が worktree 内で立てた ivy-serve.py 等が、削除後も消えたディレクトリを配信し
    続けポートを食う漏れの封じ(bugs/2026-07-10)。lsof は一致0件で非0終了する ── 握り潰す。"""
    try:
        out = subprocess.run(["lsof", "-nP", "-w", "-a", "-d", "cwd", "+D", path],
                             capture_output=True, text=True, timeout=10).stdout
    except Exception:
        out = ""
    pids, killed = set(), []
    for line in out.splitlines()[1:]:               # ヘッダ行を捨てる
        parts = line.split()
        if len(parts) >= 2 and parts[1].isdigit():
            pids.add(int(parts[1]))
    for pid in pids:
        try:
            os.kill(pid, signal.SIGTERM)
            killed.append(pid)
        except ProcessLookupError:
            pass
    return killed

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
    """view html のマーカー gen が canonical と一致するか。canonical が読めない時は fail-open で True。
    全読みする(上限 8MB)── 窓読み(頭16KB+末尾32KB)は刺し層自身の成長と競争して再発した:
    層が 32KB を超えた時点で開始マーカーが末尾窓の外に落ち、再び旧世代と誤判定
    (bugs 2026-07-08 の2件目)。上限は vendor 入り view(Mermaid 焼き込み 3.4MB)を通す値
    (2MB では即日引っかかった 2026-07-08)。"""
    gen = current_gen()
    if gen is None:
        return True
    try:
        if os.path.getsize(path) > 8 * 1024 * 1024:   # 想定外の巨大物だけ諦める
            return False
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            blob = f.read()
    except OSError:
        return False
    m = re.search(r"ivy:strike-layer gen=(\d+)", blob)
    if not m:
        return False
    return int(m.group(1)) == gen

def resolve_md(src: str, must_exist: bool = True):
    """ROOT 配下の .md に解決できれば絶対パスを返す。だめなら None。
    must_exist=False は chatappend 用(agent-chat.md の初回作成)── 親ディレクトリの実在は要求する。"""
    if not src or not src.endswith(".md"):
        return None
    path = os.path.realpath(os.path.join(ROOT, src))
    if not path.startswith(os.path.realpath(ROOT) + os.sep):
        return None
    if must_exist and not os.path.isfile(path):
        return None
    if not must_exist and not os.path.isdir(os.path.dirname(path)):
        return None
    return path

def under_home(real: str) -> bool:
    """realpath 済みパスが HOME 配下(HOME 自身も含む)かどうか。"""
    return real == HOME_REAL or real.startswith(HOME_REAL + os.sep)


# ── ファイル名検索(/api/search)の索引 ────────────────────────────────────────
# ── .ivyignore ──「人の目から隠す」台帳(owner 裁定 2026-07-15「gitignore の人間版」)────────────
# 置き場 = ツリーの根の直下(<root>/.ivyignore)。gitignore と同じ書き味のテキストで、IDE で直接
# 編集できるし、commit するかは owner が選べる(git とは無関係 ── 隠す相手は人の目)。
# 効く先 = Files ツリー(/api/ls)と ファイル名検索(/api/search)の両方(owner 裁定)。
# 方式 = 隠す側を書く(既定は全部見える)。新しい repo を置いたら勝手に見える方が実運用に合う。
#
# 対応する書き方(gitignore の実用的な部分集合 ── 全仕様は追わない):
#   name          名前が一致(どの階層でも)。dir でも file でも。
#   name/         dir だけ(末尾 / )
#   *.log         basename の glob
#   /foo          根の直下だけに固定(先頭 / )
#   foo/bar       根からの相対パスで一致
#   !pattern      打ち消し(後の行が勝つ ── gitignore と同じ「最後に一致した規則が決める」)
#   # と空行      注釈・無視
_IVYIGNORE = ".ivyignore"
_ivyignore_cache = {}        # {root: (mtime, [(negate, pat), ...])}


def _ivyignore_rules(root):
    """<root>/.ivyignore を読んで規則列にする。mtime でキャッシュ(毎 ls で読み直さない)。"""
    f = os.path.join(root, _IVYIGNORE)
    try:
        mt = os.path.getmtime(f)
    except OSError:
        _ivyignore_cache.pop(root, None)
        return []
    hit = _ivyignore_cache.get(root)
    if hit and hit[0] == mt:
        return hit[1]
    rules = []
    try:
        with open(f, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                neg = line.startswith("!")
                if neg:
                    line = line[1:].strip()
                if line:
                    rules.append((neg, line))
    except OSError:
        return []
    _ivyignore_cache[root] = (mt, rules)
    return rules


def _ivyignore_hidden(rules, rel, is_dir):
    """rel(根からの相対パス・区切りは /)が隠す対象か。最後に一致した規則が決める(gitignore 流)。"""
    if not rules:
        return False
    base = rel.rsplit("/", 1)[-1]
    hidden = False
    for neg, pat in rules:
        p = pat
        dir_only = p.endswith("/")
        if dir_only:
            p = p[:-1]
        if dir_only and not is_dir:
            continue
        anchored = p.startswith("/")
        if anchored:
            p = p[1:]
        if anchored or "/" in p:
            m = fnmatch.fnmatch(rel, p) or rel == p or rel.startswith(p + "/")
        else:
            m = fnmatch.fnmatch(base, p) or base == p
        if m:
            hidden = not neg
    return hidden


# 検索の索引から外す dir 名(.ivyignore とは別の層 ── こちらは「現実的な時間で返す」ための機械的な
# 足切りで、人の好みではない)。ここを削ると HOME 直下の Library(数十万 entry)や各所の
# node_modules に潜り、索引が現実的な時間で作れなくなる。
_SEARCH_PRUNE = {".git", "node_modules", "Library", "miniforge3", ".venv", "venv",
                 "__pycache__", ".cache", ".Trash", "vendor", "dist", "build",
                 ".next", ".pytest_cache", "chrome-for-testing", "go", "Applications",
                 "Movies", "Music", "Pictures", "chrome-profile"}
_SEARCH_TTL = 20.0          # 秒。打鍵ごとの絞り込みはこの間 in-memory で即答する。
# 索引の上限。HOME 全体の実測が ~165k ファイル(2026-07-15)なので、それを収めきる値にする ──
# 上限に達すると DFS の途中で subtree ごと索引から落ち、「在るのに出ない」= 精度が酷い に逆戻りする。
# 既定 scope は「今のフォルダ」(repo なら数千件・60ms)で、HOME 全体は保険。
_SEARCH_CAP = 400000
_SEARCH_BUDGET = 6.0        # 1回の走査の壁時計上限(秒)。超過は truncated=True で面に出す。
_search_cache = {}          # {root: (stamp, [(path, name)], truncated)}
_search_lock = threading.Lock()


def _search_index(root):
    """root 配下のファイル一覧 [(path, name)] を返す。TTL 内はキャッシュ。
    毎打鍵で歩き直すと HOME で 2 秒かかるので、一度歩いたら in-memory で絞る(⌘P の作法)。
    .ivyignore で隠した物は索引に入れない(owner 裁定 2026-07-15 ── 見せない物が検索に出るのは矛盾)。
    キャッシュ鍵に .ivyignore の mtime を混ぜる ── 混ぜないと編集しても TTL(20s)の間だけ古い索引が
    生き残り「隠したのに出る」ことになる。"""
    rules = _ivyignore_rules(root)
    try:
        ig_mt = os.path.getmtime(os.path.join(root, _IVYIGNORE))
    except OSError:
        ig_mt = 0
    key = (root, ig_mt)
    now = time.time()
    with _search_lock:
        hit = _search_cache.get(key)
        if hit and now - hit[0] < _SEARCH_TTL:
            return hit[1], hit[2]
    names, truncated = [], False
    deadline = now + _SEARCH_BUDGET
    stack = [root]
    while stack:
        if len(names) >= _SEARCH_CAP or time.time() > deadline:
            truncated = True
            break
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    try:
                        is_dir = e.is_dir(follow_symlinks=False)
                    except OSError:
                        continue
                    rel = os.path.relpath(e.path, root)
                    if rules and _ivyignore_hidden(rules, rel, is_dir):
                        continue                       # dir なら subtree ごと索引に入れない
                    if is_dir:
                        if e.name not in _SEARCH_PRUNE:
                            stack.append(e.path)
                    else:
                        names.append((e.path, e.name))
        except OSError:
            continue
    with _search_lock:
        if len(_search_cache) > 8:               # 素朴な上限(scope は数個しか使わない)
            _search_cache.clear()
        _search_cache[key] = (time.time(), names, truncated)
    return names, truncated


def _set_xml_attrs(tag: str, attrs: dict) -> str:
    """1つの XML タグ文字列(<foo .../> か <foo ...>)に属性を設定/差し替えする。self-closing 維持。"""
    self_close = tag.rstrip().endswith("/>")
    for k, v in attrs.items():
        if re.search(r'\b' + k + r'="[^"]*"', tag):
            tag = re.sub(r'\b' + k + r'="[^"]*"', k + '="' + v + '"', tag)
        elif self_close:
            tag = re.sub(r'/>\s*$', ' ' + k + '="' + v + '"/>', tag)
        else:
            tag = re.sub(r'>\s*$', ' ' + k + '="' + v + '">', tag)
    return tag


def force_print_layout(src: str, dst: str):
    """xlsx を読み、各 worksheet に「グリッド線+行番号/列名ヘッダ+幅フィット」の print 設定を
    CT_Worksheet の schema 順を守って注入したコピーを dst に書く(owner 2026-07-09「完全に忠実に
    出るようにしたい」── LibreOffice 実エンジンの忠実度を保ちつつ、印刷レイアウト由来の崩れ
    〔ヘッダ無し・グリッド無し・列切れ・黒余白〕だけを矯正)。stdlib zipfile のみ・マクロ不要。
    fitToWidth=1/fitToHeight=0 は sheetPr/pageSetUpPr/@fitToPage=1 が立って初めて効く。
    実 xlsx(Excel/LibreOffice 由来)はほぼ必ず <pageMargins/> を持つのでそこを錨にする。
    どこかで失敗したら例外を投げ、呼び手は原本の変換に fallback する。"""
    with zipfile.ZipFile(src, "r") as zin:
        items = [(n, zin.read(n)) for n in zin.namelist()]

    def patch_ws(xml_bytes: bytes) -> bytes:
        s = xml_bytes.decode("utf-8")
        # 1) sheetPr / pageSetUpPr@fitToPage=1(幅フィットを効かせる前提スイッチ)
        if "<sheetPr" in s:
            if "<pageSetUpPr" in s:
                s = re.sub(r'<pageSetUpPr\b[^>]*/?>',
                           lambda m: _set_xml_attrs(m.group(0), {"fitToPage": "1"}), s, count=1)
            else:
                m = re.search(r'<sheetPr\b[^>]*?/>', s)
                if m:  # self-closing の sheetPr を開閉に展開して子を入れる
                    s = s[:m.start()] + m.group(0)[:-2] + '><pageSetUpPr fitToPage="1"/></sheetPr>' + s[m.end():]
                else:
                    s = re.sub(r'</sheetPr>', '<pageSetUpPr fitToPage="1"/></sheetPr>', s, count=1)
        else:  # sheetPr は CT_Worksheet の最初の子
            s = re.sub(r'(<worksheet\b[^>]*?>)',
                       r'\1<sheetPr><pageSetUpPr fitToPage="1"/></sheetPr>', s, count=1)
        # 2) printOptions(既存除去 → pageMargins の直前へ)。グリッド線+行列ヘッダを印刷対象に。
        s = re.sub(r'<printOptions\b[^>]*/?>', '', s)
        po = '<printOptions gridLines="1" gridLinesSet="1" headings="1"/>'
        # 3) pageSetup fitToWidth=1 fitToHeight=0(scale は fitTo と排他なので除去)
        if re.search(r'<pageSetup\b', s):
            s = re.sub(r'<pageSetup\b[^>]*/?>',
                       lambda m: _set_xml_attrs(re.sub(r'\s+scale="[^"]*"', '', m.group(0)),
                                                {"fitToWidth": "1", "fitToHeight": "0"}), s, count=1)
            new_ps = ''
        else:
            new_ps = '<pageSetup fitToWidth="1" fitToHeight="0" orientation="portrait"/>'
        # 4) schema 順で配置: printOptions → pageMargins → pageSetup
        if re.search(r'<pageMargins\b', s):
            s = re.sub(r'(<pageMargins\b)', po + r'\1', s, count=1)
            if new_ps:
                s = re.sub(r'(<pageMargins\b[^>]*/>)', r'\1' + new_ps, s, count=1)
        else:  # pageMargins 不在(稀)── pageSetup 以降の兄弟か </worksheet> の手前へ塊で挿入
            block = po + new_ps
            anchor = re.search(r'<(headerFooter|rowBreaks|colBreaks|drawing|legacyDrawing|tableParts|extLst)\b', s)
            if anchor:
                s = s[:anchor.start()] + block + s[anchor.start():]
            else:
                s = s.replace('</worksheet>', block + '</worksheet>', 1)
        return s.encode("utf-8")

    with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as zout:
        for n, data in items:
            if n.startswith("xl/worksheets/") and n.endswith(".xml") and "/_rels/" not in n:
                try:
                    data = patch_ws(data)
                except Exception:
                    pass  # このシートだけ原本のまま(全体は継続)
            zout.writestr(n, data)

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
          "venv", ".venv", "__pycache__", "Applications", "Movies", "Music", "Pictures",
          # worktree は project ではない(daemon の registerProject と同じ規則)──
          # worker の worktree コピーが repo カードとして索引に並ぶのは冗長(owner 2026-07-09)
          "ivy-worktrees"}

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


# cross-origin 許可を出してよい origin は「同じマシンのローカル面」だけ。
# localhost と 127.0.0.1 は同一 host でも別 origin(comment 参照)なので workbench の
# 集約 fetch には CORS が要る ── だが ACAO:* は被害者ブラウザで開いた任意の外部サイト
# にも HOME 配下ファイルの読取を許してしまう(/api/file・same-origin policy 越え)。
# よってローカル origin のみ echo し、それ以外には ACAO を付けない。
_LOCAL_HOSTS = {"localhost", "127.0.0.1", "[::1]", "::1"}

def _local_origin(origin):
    """Origin ヘッダがローカル面(localhost/127.0.0.1/::1、任意ポート)なら True。"""
    if not origin:
        return False
    try:
        u = urllib.parse.urlsplit(origin)
    except Exception:
        return False
    if u.scheme not in ("http", "https"):
        return False
    return (u.hostname or "").lower() in _LOCAL_HOSTS or u.netloc.split(":", 1)[0] in _LOCAL_HOSTS


class Handler(http.server.SimpleHTTPRequestHandler):
    def _send_cors(self):
        # ローカル origin のみ反射。外部サイトには何も付けない(browser が読取を拒む)。
        origin = self.headers.get("Origin")
        if origin and _local_origin(origin):
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Vary", "Origin")

    def end_headers(self):
        # view = 編集できる真実 — ブラウザのヒューリスティックキャッシュで旧版が出続けるのを禁じる
        # (キャッシュ無効化 ── 全応答に no-store)。
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, format, *args):
        # WS token(?token=…)を access log から伏せる ── 起動 token は秘密。
        msg = format % args
        msg = re.sub(r"token=[^&\s\"]+", "token=REDACTED", msg)
        sys.stderr.write("%s - - [%s] %s\n" % (self.address_string(), self.log_date_time_string(), msg))

    def _json(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._send_cors()  # 集約 view は 127.0.0.1、ページは localhost ── 同 host でも別 origin。だが * は外部サイトにも読取を許すのでローカル origin のみ反射(_send_cors)。
        self.end_headers()
        self.wfile.write(body)

    def _serve_workbench(self, scope=None):
        # scope = {"name","path"} ── /<repo名> で入った時。workbench に焼き込み、repo セレクトを封じる。
        wb_path = os.path.join(TPL_DIR, "workbench.html")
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
        tpl_dir = TPL_DIR
        # Monaco ローダーも canonical 単一ソースから配信時展開(strike-layer と同型)。
        # window.IvyMonaco を1回だけ定義し、workbench の file/code タブが使う。
        try:
            with open(os.path.join(tpl_dir, "monaco-loader.js"), "r", encoding="utf-8") as f:
                mon_js = f.read()
        except OSError:
            mon_js = None
        if mon_js is not None:
            html = data.decode("utf-8")
            mon_repl = "<!-- ivy:monaco-loader -->\n<script>\n%s</script>\n<!-- /ivy:monaco-loader -->" % mon_js
            html = re.sub(r"<!-- ivy:monaco-loader[^>]*-->.*?<!-- /ivy:monaco-loader -->",
                          lambda _: mon_repl, html, flags=re.S)
            data = html.encode("utf-8")
        # in-page 端末(xterm.js)も canonical 単一ソースから配信時展開(strike-layer と同型)。
        # workbench の term タブが使う window.IvyTerm を1回だけ定義。
        try:
            with open(os.path.join(tpl_dir, "ivy-term.js"), "r", encoding="utf-8") as f:
                term_js = f.read()
        except OSError:
            term_js = None
        if term_js is not None:
            html = data.decode("utf-8")
            term_repl = "<!-- ivy:ivy-term -->\n<script>\n%s</script>\n<!-- /ivy:ivy-term -->" % term_js
            html = re.sub(r"<!-- ivy:ivy-term[^>]*-->.*?<!-- /ivy:ivy-term -->",
                          lambda _: term_repl, html, flags=re.S)
            data = html.encode("utf-8")
        inj = "<script>window.__IVY_WS_TOKEN = %s;</script>" % json.dumps(WS_TOKEN)
        if scope is not None:
            inj += ("<script>window.IVY_SCOPE = %s;</script>"
                    % json.dumps({"name": scope["name"], "path": scope["path"]}, ensure_ascii=False))
        if inj:
            html = data.decode("utf-8")
            html = html.replace("<body>", "<body>\n" + inj, 1)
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
        # .ivyignore はツリーの根に1枚(<root>/.ivyignore)── パターンはその根からの相対で書く。
        # client が root を渡す(省略時は path 自身を根とみなす = 単独で叩いた時も壊れない)。
        rvals = qs.get("root")
        root = os.path.realpath(rvals[0]) if rvals else real
        if not (under_home(root) and os.path.isdir(root)):
            root = real
        rules = _ivyignore_rules(root)
        show_hidden = qs.get("showhidden", ["0"])[0] in ("1", "true")   # 選択モードでは隠した物も出す
        try:
            names = os.listdir(real)
        except PermissionError:
            return self._json(200, {"path": real, "entries": []})
        entries = []
        for name in names:
            # 隠しファイルも全部見せる(owner 2026-07-13「.claude 等のエンジニア側が見えない・全部見えるように」)。
            # 「人の目から隠す」のは .ivyignore だけ(owner 2026-07-15)── OS の隠し属性では隠さない。
            full = os.path.join(real, name)
            try:
                mtime = os.stat(full).st_mtime
            except OSError:
                mtime = 0.0
            is_dir = os.path.isdir(full)
            rel = os.path.relpath(full, root)
            hidden = bool(rules) and _ivyignore_hidden(rules, rel, is_dir)
            if hidden and not show_hidden:
                continue
            e = {"name": name, "dir": is_dir, "mtime": mtime}
            if hidden:
                e["hidden"] = True          # 選択モードで「今 隠れている」と示すため
            entries.append(e)
        # 並び: フォルダ先頭 → 各群を更新日時の新しい順(owner 2026-07-15「更新日付が新しい順」)。
        # 純粋な日付混在(dir/file 混ぜ)より tree の可読性を優先しフォルダは先頭に束ねる。
        entries.sort(key=lambda e: (not e["dir"], -e["mtime"]))
        return self._json(200, {"path": real, "entries": entries, "root": root,
                                "ivyignore": bool(rules)})

    def _api_ivyignore(self, qs):
        # GET: <root>/.ivyignore の中身を返す(無ければ空)。人が IDE で直接開いて編集してもよい
        # ── ここは UI の選択モードが使う口で、ファイルが真実(owner 裁定 2026-07-15)。
        rvals = qs.get("root")
        root = os.path.realpath(rvals[0]) if rvals else HOME
        if not (under_home(root) and os.path.isdir(root)):
            return self._json(400, {"error": "root が HOME 配下の実在ディレクトリでない"})
        f = os.path.join(root, _IVYIGNORE)
        try:
            with open(f, "r", encoding="utf-8") as fh:
                content = fh.read()
        except OSError:
            content = ""
        return self._json(200, {"root": root, "path": f, "content": content})

    def _api_ivyignore_save(self, length):
        # POST {root, hide?: [abs path], unhide?: [abs path], content?: str}
        #   content を渡せば全文置換。hide/unhide なら「その1行を足す/消す」の最小編集にする
        #   ── 人が手で書いた注釈や順序を、UI のチェック操作で壊さないため。
        req = self._read_body(length)
        if not isinstance(req, dict):
            return self._json(400, {"error": "JSON body が要る"})
        root = os.path.realpath(req.get("root") or HOME)
        if not (under_home(root) and os.path.isdir(root)):
            return self._json(400, {"error": "root が HOME 配下の実在ディレクトリでない"})
        f = os.path.join(root, _IVYIGNORE)
        if "content" in req:
            try:
                with open(f, "w", encoding="utf-8") as fh:
                    fh.write(req["content"])
            except OSError as e:
                return self._json(500, {"error": f"書けない: {e}"})
            _ivyignore_cache.pop(root, None)
            return self._json(200, {"ok": True, "path": f})
        try:
            with open(f, "r", encoding="utf-8") as fh:
                lines = fh.read().split("\n")
        except OSError:
            lines = ["# ivy の Files ツリー/検索から隠す物(人の目から隠すだけ ── git とは無関係)",
                     "# 書き味は .gitignore と同じ。ivy の左サイドバーの選択モードからも編集できる。",
                     ""]
        def rel_of(p):
            rp = os.path.realpath(p)
            if not (rp == root or rp.startswith(root + os.sep)):
                return None
            r = os.path.relpath(rp, root)
            return ("/" + r + "/") if os.path.isdir(rp) else ("/" + r)
        added, removed = [], []
        for p in req.get("hide", []) or []:
            r = rel_of(p)
            if r and r not in lines:
                lines.append(r)
                added.append(r)
        for p in req.get("unhide", []) or []:
            r = rel_of(p)
            if not r:
                continue
            # UI で隠した行(/rel 形式)だけを消す。人が手で書いた `*.log` 等のパターンには触らない
            # ── 消したいなら人がファイルを直接編集する(UI が人の記述を勝手に消さない)。
            if r in lines:
                lines = [x for x in lines if x != r]
                removed.append(r)
        try:
            with open(f, "w", encoding="utf-8") as fh:
                fh.write("\n".join(lines).rstrip("\n") + "\n")
        except OSError as e:
            return self._json(500, {"error": f"書けない: {e}"})
        _ivyignore_cache.pop(root, None)
        return self._json(200, {"ok": True, "path": f, "added": added, "removed": removed})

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
        return self._json(200, {"path": real, "size": size, "sha": sha12(data),
                                "content": data.decode("utf-8", errors="replace")})

    def _api_search(self, qs):
        # explorer のファイル名検索(VS Code の ⌘P 相当)。scope 配下を os.scandir で歩き、
        # 名前がクエリに一致するファイルを順位つきで返す [{path, name, rel, score}]。
        #
        # 2026-07-15 に全文 grep から切替(owner 裁定「ファイル名検索だけ」)。旧実装は rg で中身を
        # 正規表現 grep しており、scope 既定が HOME だったため毎回 8 秒の timeout に達し、例外を
        # 握り潰して matches:[] を返していた ── client はそれを「一致なし」と表示するので、
        # 「8秒待って必ずゼロ件」= 精度が酷い、の正体だった(実測: HOME 8.03s/0件・repo 0.03s/115件)。
        # 中身の検索は端末で rg を打つ(owner 裁定)。
        #
        # 一致は2段。(1) 部分一致(名前にクエリがそのまま入る)(2) サブシーケンス一致(文字が順に
        # 現れる)。正規表現としては解釈しない ── "a.md" の "." が任意文字になる旧挙動を断つ。
        # 順位は「人が探しに行く順」に寄せる: 完全一致 > 前方一致 > 部分一致 > サブシーケンス。
        # 同点は、連続して当たるほど・語の頭(先頭 / 区切り -_. の直後)に当たるほど・名前が短いほど強い。
        q = (qs.get("q", [""])[0] or "").strip()
        if not q:
            return self._json(200, {"matches": []})
        scope = qs.get("scope", [HOME])[0]
        root = os.path.realpath(os.path.expanduser(scope))
        if not (under_home(root) and os.path.isdir(root)):
            root = HOME
        ql = q.lower()

        def _boundary(nl, i):
            return i == 0 or nl[i - 1] in "-_. /"

        def score(name):
            nl = name.lower()
            i = nl.find(ql)
            if i >= 0:
                if nl == ql:
                    return 5000                         # 完全一致
                base = 3000 if i == 0 else (2000 if _boundary(nl, i) else 1000)
                return base - i * 4 - len(nl)           # 前方 > 語頭 > 途中。短い名前が強い。
            # サブシーケンス: 貪欲に当てつつ、連続と語頭にボーナス
            j, bonus, prev = 0, 0, -2
            for k, ch in enumerate(nl):
                if j < len(ql) and ch == ql[j]:
                    if k == prev + 1:
                        bonus += 8                      # 連続して当たる
                    if _boundary(nl, k):
                        bonus += 12                     # 語の頭に当たる(wbh → work-bench.html 型)
                    prev = k
                    j += 1
            if j < len(ql):
                return None
            return 500 + bonus - len(nl)

        names, truncated = _search_index(root)
        hits = []
        for path, name in names:
            s = score(name)
            if s is not None:
                hits.append({"path": path, "name": name,
                             "rel": os.path.relpath(path, root), "score": s})
        hits.sort(key=lambda h: (-h["score"], len(h["rel"])))
        return self._json(200, {"matches": hits[:200], "scope": root,
                                "walked": len(names), "truncated": truncated,
                                "total": len(hits)})

    def _api_pickfolder(self, qs):
        # macOS native の folder 選択には osascript の Finder picker を使う。
        # ダイアログを出す(owner 2026-07-13「finder を表示して選べる方がありがたい」)。ThreadingHTTPServer
        # なので選択中も他リクエストは生きる。返した path は呼び手が Files ツリーの根にする。
        start = qs.get("start", [""])[0]
        real = os.path.realpath(start) if start else HOME
        if not os.path.isdir(real):
            real = HOME
        # AppleScript 文字列に埋める前に " をエスケープ(パスに " は稀だが安全側)
        loc = real.replace("\\", "\\\\").replace('"', '\\"')
        # with invisibles = 隠しフォルダ(.claude 等)も native ダイアログに出す(owner 2026-07-13)。
        script = ('POSIX path of (choose folder with prompt "ivy: 開くフォルダを選ぶ" '
                  'default location POSIX file "' + loc + '" with invisibles)')
        try:
            out = subprocess.run(["osascript", "-e", script], capture_output=True, text=True, timeout=180)
        except Exception as e:
            return self._json(200, {"error": str(e)})
        if out.returncode != 0:                       # cancel は -128(returncode 1)
            return self._json(200, {"cancelled": True})
        path = out.stdout.strip().rstrip("/")
        if not path:
            return self._json(200, {"cancelled": True})
        return self._json(200, {"path": path})

    def _vendor_static(self, sub, rest):
        # vendored 資産(SKILL_DIR/vendor/<sub>)の静的配信。monaco = no-build AMD loader が
        # loader.js / editor.main を、xterm = <script> が xterm.js / addon-*.js / xterm.css を fetch。
        # path traversal ガード ── realpath が vendor/<sub> 配下に留まる時だけ返す。
        base = os.path.realpath(os.path.join(SKILL_DIR, "vendor", sub))
        real = os.path.realpath(os.path.join(base, rest))
        if not (real == base or real.startswith(base + os.sep)) or not os.path.isfile(real):
            return self._json(404, {"error": f"not a vendored {sub} file"})
        ctype = mimetypes.guess_type(real)[0] or "application/octet-stream"
        if real.endswith(".js"):
            ctype = "text/javascript; charset=utf-8"
        with open(real, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "max-age=86400")   # version pin 済み ── 1日キャッシュ可
        self.end_headers()
        self.wfile.write(data)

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

    # daemon は session を跨いで生きる常駐(view server と同格)。落ちていれば detached で
    # 立て直してから中継する。
    # 注意: strikes watcher の「nohup 切り離し禁止」は exit=通知 パターンの話で、
    # 常駐 server には当たらない(ivy-serve 自身と同じ扱い)。
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path == "/":
            # index(repo カード一覧)は退役(owner 2026-07-13「この画面もう要らない」)── 全 repo は
            # workbench から ~ ホーム全体 / Finder / Files を辿れる。/ は workbench に直行。
            return self._serve_workbench()
        if parsed.path == "/workbench.html":
            return self._serve_workbench()
        # /<repo名> = その repo に固定した workbench(1階層・英数と -_. のみ)
        m_scope = re.fullmatch(r"/([A-Za-z0-9._-]+)", parsed.path)
        if m_scope and not parsed.path.endswith(".html"):
            name = m_scope.group(1)
            for rp in find_repos():
                if os.path.basename(rp["path"]) == name:
                    return self._serve_workbench(scope={"name": name, "path": rp["path"]})
        if parsed.path == "/api/scan":
            return self._json(200, {"servers": scan_servers()})
        if parsed.path == "/api/repos":
            return self._json(200, {"repos": find_repos()})
        if parsed.path == "/api/ls":
            return self._api_ls(qs)
        if parsed.path == "/api/ivyignore":
            return self._api_ivyignore(qs)
        if parsed.path == "/api/file":
            return self._api_file(qs)
        if parsed.path == "/api/search":
            return self._api_search(qs)
        if parsed.path == "/api/gitstatus":
            return self._api_gitstatus(qs)
        if parsed.path == "/api/filelog":
            return self._api_filelog(qs)
        if parsed.path == "/api/outline":
            return self._api_outline(qs)
        if parsed.path == "/api/lint":
            return self._api_lint(qs)
        if parsed.path == "/api/pickfolder":
            return self._api_pickfolder(qs)
        if parsed.path.startswith("/vendor/monaco/"):
            return self._vendor_static("monaco", parsed.path[len("/vendor/monaco/"):])
        if parsed.path.startswith("/vendor/xterm/"):
            return self._vendor_static("xterm", parsed.path[len("/vendor/xterm/"):])
        if parsed.path == "/raw":
            return self._raw(qs)
        if parsed.path == "/api/viewdiff":
            return self._viewdiff(qs)
        if parsed.path == "/api/viewseen":
            return self._viewseen(qs)
        if parsed.path == "/api/lavish":
            return self._api_lavish(qs)
        if parsed.path == "/api/lavishpresence":
            return self._api_lavishpresence(qs)
        if parsed.path == "/api/watcherstatus":
            return self._api_watcherstatus()
        if parsed.path == "/api/termws":
            return self._api_termws(qs)
        if parsed.path == "/api/xlsx":
            return self._api_xlsx(qs)
        if parsed.path == "/api/xlsxpdf":
            return self._api_xlsxpdf(qs)
        if parsed.path == "/api/xlsximg":
            return self._api_xlsximg(qs)
        if parsed.path == "/api/viewevents":
            return self._api_viewevents(qs)
        if parsed.path == "/api/treeevents":
            return self._api_treeevents(qs)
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

    def _lavish_open_session(self, path):
        """lavish session を確保して {"url","status"} を返す。まず :4387 へ直 POST(server 生存時 ~10ms)、
        落ちていれば npx spawn(server 起動込み・初回は遅い)。失敗は例外でなく None を返す。"""
        try:
            body = json.dumps({"file": path}).encode("utf-8")
            req = urllib.request.Request(f"http://127.0.0.1:{LAVISH_PORT}/api/sessions",
                                         data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=2) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            pass
        npx = shutil.which("npx") or "/opt/homebrew/bin/npx"
        if not os.path.isfile(npx):
            return None
        try:
            out = subprocess.run([npx, "-y", "lavish-axi", path, "--no-open"],
                                 capture_output=True, text=True, timeout=120).stdout
        except Exception:
            return None
        m = re.search(r'url:\s*"?(http://[^\s"]+)', out)
        return {"url": m.group(1), "status": "opened"} if m else None

    def _api_lavish(self, qs):
        # (c) 決着 2026-07-08: 1枚の view の刺し loop を lavish-axi(外部 MIT CLI)に委ねる口。
        # workbench はこの URL を右ペインに iframe で載せる(殻=自前 / loop=lavish の分界・pilot 実測1/3)。
        # 注記が agent に届くには agent 側が `npx -y lavish-axi poll <view>` を張っている必要がある(poll-mechanism.md)。
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        j = self._lavish_open_session(path)
        if j is None or not j.get("url"):
            return self._json(502, {"error": "lavish session を立てられない(npx/node の有無と ~/.lavish-axi/server.log を見る)"})
        return self._json(200, {"url": j["url"], "status": j.get("status", "")})

    def _api_lavishpresence(self, qs):
        # presence は lavish が SSE でしか出さない(REST 口が無い・CORS ヘッダも無い)ので、
        # server 側で GET /events/<key> を覗き読みして最初の agent-presence を返すプロキシ。
        # session の発見は state.json の直読み ── /api/sessions を叩くと session を勝手に
        # 立てる副作用があるため、presence 確認では絶対に使わない。
        # 解析根拠 = _dev/shell-analysis-2026-07-08.md(computePresence: listening/working/waiting)。
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        state_dir = os.environ.get("LAVISH_AXI_STATE_DIR") or os.path.join(HOME, ".lavish-axi")
        try:
            state = json.load(open(os.path.join(state_dir, "state.json"), encoding="utf-8"))
            sess = next((s for s in state.get("sessions", {}).values()
                         if os.path.realpath(s.get("file", "")) == os.path.realpath(path)), None)
        except Exception:
            sess = None
        if sess is None:
            return self._json(200, {"presence": "none"})     # session 無し=presence 無し(エラーにしない)
        if sess.get("status") == "ended":
            return self._json(200, {"presence": "ended"})
        if not port_listening(LAVISH_PORT):
            return self._json(200, {"presence": "none"})     # server 停止中(session は state に眠っている)
        key = sess["key"]
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{LAVISH_PORT}/events/{key}")
            with urllib.request.urlopen(req, timeout=3) as r:
                # SSE は行単位で読む ── read(N) は N バイト揃うまでブロックして timeout する
                pending = False
                for _ in range(200):
                    line = r.readline()
                    if not line:
                        break
                    if line.strip() == b"event: agent-presence":
                        pending = True
                    elif pending and line.startswith(b"data: "):
                        state = json.loads(line[6:].decode("utf-8")).get("state", "waiting")
                        return self._json(200, {"presence": state})
        except Exception:
            pass
        return self._json(200, {"presence": "none"})

    def _api_watcherstatus(self):
        # strikes watcher の生死(bugs/2026-07-07_watcher-wake-silent.md の「沈黙」を殻の側で可視化)
        try:
            r = subprocess.run(["pgrep", "-f", "watch_strikes.sh"], capture_output=True, timeout=5)
            return self._json(200, {"alive": r.returncode == 0})
        except Exception:
            return self._json(200, {"alive": False})

    def _api_termws(self, qs):
        # WebSocket で in-page xterm.js に PTY を配る。接続スレッドがここに常駐する。
        # 端末は in-process PTY registry の1経路に揃える。
        name = qs.get("name", ["main"])[0]
        if not re.fullmatch(r"[a-z0-9_-]{1,24}", name):
            return self._json(400, {"error": "端末名は [a-z0-9_-]{1,24}"})
        cwd = qs.get("cwd", [None])[0]
        if cwd:
            cwd = os.path.realpath(os.path.expanduser(cwd))
            if not (under_home(cwd) and os.path.isdir(cwd)):
                return self._json(400, {"error": "cwd が HOME 配下の実在ディレクトリでない"})
        key = self.headers.get("Sec-WebSocket-Key")
        if not key or "websocket" not in (self.headers.get("Upgrade", "") or "").lower():
            return self._json(426, {"error": "WebSocket upgrade が必要"})
        # ── WS 認証(plan Security): loopback + 厳密 Origin/Host + 起動 token。欠落 Origin は拒否。──
        if self.client_address[0] not in ("127.0.0.1", "::1"):
            return self._json(403, {"error": "forbidden"})
        if self.headers.get("Origin") not in EXPECTED_ORIGINS:
            return self._json(403, {"error": "bad origin"})
        if self.headers.get("Host") not in EXPECTED_HOSTS:
            return self._json(403, {"error": "bad host"})
        tok = qs.get("token", [""])[0]
        if not tok or not hmac.compare_digest(tok, WS_TOKEN):
            return self._json(403, {"error": "bad token"})
        # ── 真実を先に確定(冪等)──
        err = self._ensure_term_tm(name, cwd=cwd)
        if err:
            return self._json(err[0], {"error": err[1]})
        # ── WS ハンドシェイク(101)。以降 self.wfile/self.rfile を hijack する ──
        self.send_response_only(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept(key))
        self.end_headers()
        self.wfile.flush()
        self.close_connection = True                    # base loop が hijack 後の socket を触らない
        self._term_pump(name)

    def _ensure_term_tm(self, name, cwd=None):
        """端末を TerminalManager で冪等に確保する。err(tuple)か None を返す。
        中身は素の login shell だけ ── claude は owner が自分で打つ(2026-07-15・41e352b)。
        以前は name=="main" や ?claude=1 で `claude --settings <hook>` を打鍵注入していたが、
        (a) 固定名が同名 PTY を冪等再利用して前の claude へ再接続する (b) claude+MCP の boot が数秒かかる
        の2つが owner の痛みで、素シェル化した(実測 284ms)。完了 glow はその hook でなく端末ベルで拾う
        (decisions 2026-07-15「完了 glow は端末ベルで拾う」)。"""
        shell = os.environ.get("SHELL") or "/bin/zsh"
        try:
            TERM_MANAGER.create(name, [shell, "-il"], cwd=cwd, on_exit=_term_on_exit)
        except Exception as e:
            return (502, f"端末を作れない: {e}")
        return None

    def _term_pump(self, name):
        # de-tmux 端末の wire protocol。接続スレッドが client→server(hello/ack/resize/input/close)を読み、
        # TerminalManager の sender スレッドが offset frame を send_cb で流す。offset frame = [>Q][payload]。
        lock = threading.Lock()
        alive = [True]
        def raw_send(payload, opcode=0x2):
            if not alive[0]:
                return
            with lock:
                try:
                    self.wfile.write(ws_frame(payload, opcode)); self.wfile.flush()
                except Exception:
                    alive[0] = False
        # client は open 直後に hello を1本送る。attach の replay 起点にするため先に読む。
        hello_through, pending = 0, None
        fr = ws_read_frame(self.rfile)
        if fr is not None and fr[0] == 0x1:
            try:
                m = json.loads(fr[1].decode("utf-8"))
                if m.get("t") == "hello":
                    hello_through = int(m.get("through", 0))
                else:
                    pending = fr
            except Exception:
                pending = fr
        elif fr is not None:
            pending = fr
        att = TERM_MANAGER.attach(name, lambda frame: raw_send(frame, 0x2), hello_through,
                                  reset_cb=lambda: raw_send(b'{"t":"reset"}', 0x1))
        if att is None:
            raw_send(b"", 0x8); return
        with TERM_CONTROL_LOCK:
            TERM_CONTROL[name] = raw_send                # 子終了時の {"t":"exit"} 宛先
        gen = att.generation
        def handle(fr):
            opcode, data = fr
            if opcode == 0x8:
                return False
            if opcode == 0x9:
                raw_send(data, 0xA)
            elif opcode == 0x1:
                try:
                    m = json.loads(data.decode("utf-8"))
                    t = m.get("t")
                    if t == "r":
                        TERM_MANAGER.resize(name, int(m["c"]), int(m["r"]))
                    elif t == "ack":
                        TERM_MANAGER.ack(name, int(m["through"]))
                except Exception:
                    pass
            elif opcode == 0x2:
                TERM_MANAGER.input(name, data, generation=gen)
            return True
        try:
            if pending is not None and not handle(pending):
                pass
            else:
                while alive[0]:
                    fr = ws_read_frame(self.rfile)
                    if fr is None or not handle(fr):
                        break
        except Exception:
            pass                                          # peer reset / socket 断 = client 離脱(traceback にしない)
        finally:
            alive[0] = False
            with TERM_CONTROL_LOCK:
                if TERM_CONTROL.get(name) is raw_send:
                    del TERM_CONTROL[name]
            TERM_MANAGER.detach(name, gen)               # 世代一致時のみ剥がす(reload の旧接続を無視)

    def _read_body(self, length):
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return None

    def _api_viewevents(self, qs):
        # SSE: view ファイルの mtime を1秒間隔で見て、変わったら reload イベントを押す(live reload・
        # scroll 復元は client 側)。lavish の chokidar→SSE の stdlib 縮退版。10分で切る(client が自動再接続)。
        path = self._view_path(qs.get("name", [""])[0])
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self._send_cors()
        self.end_headers()
        try:
            last = os.path.getmtime(path)
            for i in range(600):
                time.sleep(1)
                try:
                    m = os.path.getmtime(path)
                except OSError:
                    break
                if m != last:
                    last = m
                    self.wfile.write(b"event: reload\ndata: {}\n\n")
                    self.wfile.flush()
                elif i % 15 == 0:
                    self.wfile.write(b": hb\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _api_treeevents(self, qs):
        # SSE: あるディレクトリ直下 entries の署名(name+mtime+size)を1秒ごとに見て、変わったら change を
        # 押す(Files ツリーのライブ反映・worker/外部の変更を open 中に映す)。_api_viewevents の dir 版。
        # 新規 dep を入れず stdlib の scandir poll(単体完結)。10分で切る(client が自動再接続)。
        vals = qs.get("path")
        path = vals[0] if vals else HOME
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.isdir(real)):
            return self._json(404, {"error": "not a HOME directory"})

        def sig():
            try:
                items = []
                with os.scandir(real) as it:
                    for e in it:
                        try:
                            st = e.stat(follow_symlinks=False)
                            items.append((e.name, int(st.st_mtime), st.st_size))
                        except OSError:
                            items.append((e.name, 0, 0))
                items.sort()
                return hash(tuple(items))
            except OSError:
                return None

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self._send_cors()
        self.end_headers()
        try:
            last = sig()
            for i in range(600):
                time.sleep(1)
                cur = sig()
                if cur is None:
                    break
                if cur != last:
                    last = cur
                    self.wfile.write(b"event: change\ndata: {}\n\n")
                    self.wfile.flush()
                elif i % 15 == 0:
                    self.wfile.write(b": hb\n\n")
                    self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _api_layoutreport(self, length):
        # 刺し層 gen=4 の layout 監査所見の受け口。<view>.layout.json に書く(strikes と混ぜない ──
        # 人の刺しの畳みと機械所見のレビューを分離)。agent は畳みの際にこのファイルを読む。
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        path = self._view_path(str(req.get("name", "")))
        if path is None:
            return self._json(404, {"error": "view not found on this server"})
        out = path[:-5] + ".layout.json" if path.endswith(".html") else path + ".layout.json"
        with open(out, "w", encoding="utf-8") as f:
            json.dump({"ts": time.strftime("%Y-%m-%dT%H:%M:%S"), "findings": req.get("findings", [])},
                      f, ensure_ascii=False, indent=1)
        return self._json(200, {"ok": True})

    def _api_xlsx(self, qs):
        path = os.path.realpath(qs.get("path", [""])[0])
        if not (under_home(path) and os.path.isfile(path)):
            return self._json(404, {"error": "not a HOME file"})
        script = os.path.join(SKILL_DIR, "scripts", "xlsx_to_json.py")
        try:
            out = subprocess.run([sys.executable, script, path], capture_output=True, text=True, timeout=30).stdout
            return self._json(200, json.loads(out))
        except Exception:
            return self._json(502, {"error": "xlsx を読めない(scripts/xlsx_to_json.py の出力が不正)"})

    SOFFICE = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
    XLSX_CACHE = os.path.join(os.path.expanduser("~/.cache"), "ivy-xlsxpdf")

    def _ensure_xlsx_pdf(self, path):
        """xlsx を print 矯正 → LibreOffice で PDF 化し、キャッシュ済み PDF パスと key を返す。
        失敗時は (None, key, (status, {"error":...})) を返す(呼び手はそれをそのまま返す)。
        /api/xlsxpdf と /api/xlsximg が共有 ── 二重変換を避ける。"""
        st = os.stat(path)
        # キーに print 矯正版マーカを含める ── 旧「素の印刷レイアウト」キャッシュを無効化する
        key = hashlib.sha256(f"{path}:{st.st_mtime_ns}:{st.st_size}:printlayout1".encode()).hexdigest()[:24]
        os.makedirs(self.XLSX_CACHE, exist_ok=True)
        pdf = os.path.join(self.XLSX_CACHE, key + ".pdf")
        if not os.path.isfile(self.SOFFICE):
            return "", key, (501, {"error": "LibreOffice が無い(HTML 表描画に fallback)"})
        if os.path.isfile(pdf):
            return pdf, key, None
        workdir = os.path.join(self.XLSX_CACHE, "work-" + key)
        os.makedirs(workdir, exist_ok=True)
        try:
            # 変換前に print 設定を矯正した一時コピーを作る(グリッド線+行列ヘッダ+幅フィット)。
            # 矯正に失敗したら原本を変換(従来どおり ── 表示できないよりは崩れても出す)。
            src_for_convert = os.path.join(workdir, "forced.xlsx")
            try:
                force_print_layout(path, src_for_convert)
            except Exception:
                src_for_convert = path
            # UserInstallation を毎回分ける ── 常用 LibreOffice のプロファイルロックと衝突しない
            subprocess.run(
                [self.SOFFICE, "--headless",
                 f"-env:UserInstallation=file://{workdir}/profile",
                 "--convert-to", "pdf", "--outdir", workdir, src_for_convert],
                capture_output=True, timeout=90)
            produced = glob.glob(os.path.join(workdir, "*.pdf"))
            if not produced:
                return "", key, (502, {"error": "変換に失敗(soffice が PDF を出さなかった)"})
            shutil.move(produced[0], pdf)
        except subprocess.TimeoutExpired:
            return "", key, (502, {"error": "変換がタイムアウト(90s)"})
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
        return pdf, key, None

    def _api_xlsxpdf(self, qs):
        # xlsx を PDF 化して Chrome 内蔵 viewer に渡す。mode=check は JSON で可否だけ返す。
        path = os.path.realpath(qs.get("path", [""])[0])
        mode = qs.get("mode", [""])[0]
        if not (under_home(path) and os.path.isfile(path)):
            return self._json(404, {"error": "not a HOME file"})
        pdf, _key, err = self._ensure_xlsx_pdf(path)
        if err:
            return self._json(err[0], err[1])
        if mode == "check":
            return self._json(200, {"ok": True})
        data = open(pdf, "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "application/pdf")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    PDFTOPPM = shutil.which("pdftoppm")

    def _api_xlsximg(self, qs):
        # xlsx を PDF 化 → poppler(pdftoppm)で各ページを PNG にラスタライズして返す。
        # 見た目モードの主経路 ── <img width:100%> にすればブラウザ viewer の fit 依存を排し、
        # 確実にペイン幅へ同期する(#view=FitH を無視する viewer 対策・owner 2026-07-09「めっちゃ細い」)。
        # 引数なし = JSON {ok, pages} でページ数。page=<k> = そのページ(1始まり)の PNG。
        path = os.path.realpath(qs.get("path", [""])[0])
        page = qs.get("page", [""])[0]
        if not (under_home(path) and os.path.isfile(path)):
            return self._json(404, {"error": "not a HOME file"})
        ppm = self.PDFTOPPM
        if not ppm:
            return self._json(501, {"error": "poppler(pdftoppm)が無い(PDF iframe に fallback)"})
        pdf, key, err = self._ensure_xlsx_pdf(path)
        if err:
            return self._json(err[0], err[1])
        img_dir = os.path.join(self.XLSX_CACHE, "img-" + key)
        done = os.path.join(img_dir, ".done")
        if not os.path.isfile(done):
            os.makedirs(img_dir, exist_ok=True)
            try:
                # 200dpi ── 900〜1600px 幅のペインで潰れず、拡大しても実用的。全ページを一括描画。
                subprocess.run([ppm, "-png", "-r", "200", pdf, os.path.join(img_dir, "p")],
                               capture_output=True, timeout=120)
                open(done, "w").close()
            except subprocess.TimeoutExpired:
                return self._json(502, {"error": "画像化がタイムアウト(120s)"})
        pages = sorted(glob.glob(os.path.join(img_dir, "p*.png")))
        if not page:
            return self._json(200, {"ok": True, "pages": len(pages)})
        try:
            idx = int(page) - 1
        except ValueError:
            return self._json(400, {"error": "page は整数"})
        if idx < 0 or idx >= len(pages):
            return self._json(404, {"error": "page 範囲外"})
        data = open(pages[idx], "rb").read()
        self.send_response(200)
        self.send_header("Content-Type", "image/png")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def _api_open(self, length):
        # reveal:true なら `open -R`(Finder で選択表示・VS Code の Reveal in Finder 相当)。
        # 既定は `open`(既定アプリで開く)。
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            path = req["path"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.exists(real)):
            return self._json(404, {"error": "not a HOME path"})
        cmd = ["open", "-R", real] if req.get("reveal") else ["open", real]
        try:
            subprocess.run(cmd, timeout=5, check=True)
        except Exception:
            return self._json(500, {"error": "open failed"})
        return self._json(200, {"ok": True})

    # Outline(Phase6a・軽量)── 言語別の正規表現でシンボルを起こす(LSP/tree-sitter 非依存)。
    # ctags(BSD)は JSON 非対応で不安定なため使わない。返し = [{name,kind,line}]。
    _OUTLINE_PATS = {
        "py": [(re.compile(r"^(\s*)(async\s+def|def)\s+(\w+)"), 3, "def"),
               (re.compile(r"^(\s*)class\s+(\w+)"), 2, "class")],
        "js": [(re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+(\w+)"), 1, "function"),
               (re.compile(r"^\s*(?:export\s+)?class\s+(\w+)"), 1, "class"),
               (re.compile(r"^\s*(?:export\s+)?(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(?[^=]*=>"), 1, "const")],
        "go": [(re.compile(r"^func\s+(?:\([^)]*\)\s*)?(\w+)"), 1, "func"),
               (re.compile(r"^type\s+(\w+)"), 1, "type")],
        "rs": [(re.compile(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+(\w+)"), 1, "fn"),
               (re.compile(r"^\s*(?:pub\s+)?(?:struct|enum|trait)\s+(\w+)"), 1, "type")],
        "sh": [(re.compile(r"^\s*(?:function\s+)?(\w+)\s*\(\)\s*\{"), 1, "func")],
    }

    def _api_outline(self, qs):
        path = (qs.get("path", [""])[0] or "").strip()
        real = os.path.realpath(os.path.expanduser(path)) if path else ""
        if not (real and under_home(real) and os.path.isfile(real)):
            return self._json(200, {"outline": []})
        ext = os.path.splitext(real)[1].lstrip(".").lower()
        key = {"py": "py", "js": "js", "jsx": "js", "ts": "js", "tsx": "js", "mjs": "js", "cjs": "js",
               "go": "go", "rs": "rs", "sh": "sh", "bash": "sh"}.get(ext)
        pats = self._OUTLINE_PATS.get(key or "")
        if not pats:
            return self._json(200, {"outline": []})
        try:
            if os.path.getsize(real) > 1024 * 1024:
                return self._json(200, {"outline": []})
            lines = open(real, "r", encoding="utf-8", errors="replace").read().splitlines()
        except Exception:
            return self._json(200, {"outline": []})
        out = []
        for i, line in enumerate(lines):
            for rx, gi, kind in pats:
                m = rx.match(line)
                if m:
                    indent = len(m.group(1)) if key == "py" else 0   # py だけ group(1)=インデント
                    out.append({"name": m.group(gi), "kind": kind, "line": i + 1, "indent": indent})
                    break
            if len(out) >= 400:
                break
        return self._json(200, {"outline": out})

    def _api_lint(self, qs):
        # Problems(Phase6a・軽量・保存時)── 言語別の構文チェックをシェルアウトし [{line,col,msg}] を返す。
        # pyflakes/tsc 非依存: py_compile / node --check / json.tool / bash -n。対象外 ext は空 []。
        path = (qs.get("path", [""])[0] or "").strip()
        real = os.path.realpath(os.path.expanduser(path)) if path else ""
        if not (real and under_home(real) and os.path.isfile(real)):
            return self._json(200, {"problems": []})
        ext = os.path.splitext(real)[1].lstrip(".").lower()
        node = shutil.which("node")
        specs = {
            "py": [sys.executable, "-m", "py_compile", real],
            "json": [sys.executable, "-m", "json.tool", real, os.devnull],
            "sh": ["bash", "-n", real], "bash": ["bash", "-n", real],
        }
        if node:
            for e in ("js", "mjs", "cjs"):
                specs[e] = [node, "--check", real]
        cmd = specs.get(ext)
        if not cmd:
            return self._json(200, {"problems": []})
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        except Exception as e:
            return self._json(200, {"problems": [], "error": str(e)})
        if r.returncode == 0:
            return self._json(200, {"problems": []})
        err = (r.stderr or r.stdout or "").strip()
        problems = []
        # 行番号を拾う(":line:col:" / "line N" / "line N column M" の各形)
        m = re.search(r":(\d+):(\d+):", err) or re.search(r"[Ll]ine (\d+)(?:\s+column\s+(\d+))?", err)
        line = int(m.group(1)) if m else 0
        col = int(m.group(2)) if (m and m.lastindex and m.group(2)) else 0
        problems.append({"line": line, "col": col, "msg": err[:400]})
        return self._json(200, {"problems": problems})

    def _api_filelog(self, qs):
        # そのファイルの git 履歴(Timeline・E-lite)── そのファイルを含む repo で git log を引く。
        # [{hash,short,date,subject}] を最大40件。非 repo/未追跡は空 [] で劣化。
        path = (qs.get("path", [""])[0] or "").strip()
        real = os.path.realpath(os.path.expanduser(path)) if path else ""
        if not (real and under_home(real) and os.path.isfile(real)):
            return self._json(200, {"log": []})
        d = os.path.dirname(real)
        try:
            r = subprocess.run(["git", "-C", d, "log", "--follow", "-n", "40",
                                "--format=%H%x1f%h%x1f%ad%x1f%s", "--date=short", "--", real],
                               capture_output=True, text=True, timeout=10)
            if r.returncode != 0:
                return self._json(200, {"log": []})
        except Exception:
            return self._json(200, {"log": []})
        log = []
        for line in r.stdout.splitlines():
            parts = line.split("\x1f")
            if len(parts) == 4:
                log.append({"hash": parts[0], "short": parts[1], "date": parts[2], "subject": parts[3]})
        return self._json(200, {"log": log})

    def _api_gitstatus(self, qs):
        # scope(repo 絶対パス)配下の `git status --porcelain` を {絶対パス: code} で返す(C-git 装飾用)。
        # code は porcelain の2文字(例 " M"変更 "??"未追跡 "A "追加)。git 不在/非 repo は空 {} で劣化。
        scope = (qs.get("scope", [""])[0] or "").strip()
        real = os.path.realpath(os.path.expanduser(scope)) if scope else ""
        if not (real and under_home(real) and os.path.isdir(real)):
            return self._json(200, {"status": {}})
        try:
            r = subprocess.run(["git", "-C", real, "status", "--porcelain", "-z", "--no-renames"],
                               capture_output=True, text=True, timeout=10)
            if r.returncode != 0:
                return self._json(200, {"status": {}})
        except Exception:
            return self._json(200, {"status": {}})
        out = {}
        for rec in r.stdout.split("\0"):
            if len(rec) < 4:
                continue
            code, rel = rec[:2], rec[3:]
            out[os.path.join(real, rel.rstrip("/"))] = code
        return self._json(200, {"status": out})

    def _api_import(self, length):
        # OS(Finder)からツリーへ drop したファイルを destDir 直下へ書き込む(Phase5)。base64 で受け、
        # HOME 配下の実在ディレクトリのみ・20MB 上限・同名は " N" を付けて衝突回避(上書きしない)。
        req = self._read_body(length)
        if not req:
            return self._json(400, {"error": "bad request body"})
        try:
            data = base64.b64decode(req["data_b64"])
        except Exception:
            return self._json(400, {"error": "data_b64 が不正"})
        if len(data) > 20 * 1024 * 1024:
            return self._json(413, {"error": "20MB 上限"})
        rdir = os.path.realpath(os.path.expanduser(str(req.get("destDir", ""))))
        if not (under_home(rdir) and os.path.isdir(rdir)):
            return self._json(400, {"error": "destDir が HOME 配下の実在ディレクトリでない"})
        name = os.path.basename(str(req.get("name", ""))).replace("/", "") or "file"
        dest = os.path.join(rdir, name)
        if os.path.exists(dest):
            stem, ext = os.path.splitext(name)
            n = 1
            while os.path.exists(os.path.join(rdir, f"{stem} {n}{ext}")):
                n += 1
            dest = os.path.join(rdir, f"{stem} {n}{ext}")
        try:
            with open(dest, "wb") as f:
                f.write(data)
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"path": dest, "name": os.path.basename(dest)})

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
        abs_path = os.path.abspath(os.path.join(attach_dir, fname))
        with open(abs_path, "wb") as f:
            f.write(data)
        # abs = agent が直接読める絶対パス(owner 2026-07-14「D&D で絶対パスが差し込まれていた」)。
        return self._json(200, {"rel": f".ivy/attachments/{fname}", "url": f"/attachments/{fname}", "abs": abs_path})

    def _chatappend(self, length):
        # チャットログは追記のみ(read-modify-write は競合で取りこぼす)。役は2値固定・ROOT の .md だけ。
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            src, role, text = req["src"], req["role"], req["text"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        # gen=14: 横断 Conversation の初回送信で agent-chat.md が無いことがある ── 追記モードで作成を許す
        path = resolve_md(src, must_exist=False)
        if path is None:
            return self._json(404, {"error": "not a repo .md"})
        role = "agent" if role == "agent" else "you"
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"\n## {role}\n{text.rstrip()}\n")
        return self._json(200, {"ok": True})

    def _chatclear(self, length):
        # clear = 削除ではなく退避(owner 刺し 2026-07-08)。.chat.md の中身を .chat.archive.md へ
        # 日付見出し付きで追記してから空にする ── 追記のみ規約(過去を書き換えない)は archive 側で守る。
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            src = req["src"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        # 対象 = view ごとの <view>.chat.md(旧)と repo 横断の agent-chat.md(gen=14)
        if not (src.endswith(".chat.md") or os.path.basename(src) == "agent-chat.md"):
            return self._json(400, {"error": ".chat.md / agent-chat.md だけが対象"})
        path = resolve_md(src)
        if path is None:
            return self._json(404, {"error": "not a repo .md"})
        body = open(path, "r", encoding="utf-8").read()
        if body.strip():
            stamp = time.strftime("%Y-%m-%d %H:%M")
            with open(path[:-len(".md")] + ".archive.md", "a", encoding="utf-8") as f:
                f.write(f"\n# cleared {stamp}\n{body.rstrip()}\n")
        with open(path, "w", encoding="utf-8") as f:
            f.write("")
        return self._json(200, {"ok": True})

    def _api_savefile(self, length):
        # サイドバーで開いたテキストファイル(.md でもコードでも)を上書き保存する。
        # 書ける範囲 = HOME 全体(owner 2026-07-13「repo 切替をやめ ~ 全体を1 workspace に」で
        # 従来の repo scope 限定を撤廃。読みは元から全 HOME・書きも揃える)。localhost・単一ユーザ・
        # 自分のマシン前提。安全枠は sha12 楽観ロック(agent 並走の上書きは 409)+ 実在ファイルのみ
        # (新規作成しない)+ 2MB 上限。scope パラメタは後方互換で受けるが無視する。
        try:
            req = json.loads(self.rfile.read(length).decode("utf-8"))
            path, base_sha, content = req["path"], req["base_sha"], req["content"]
        except Exception:
            return self._json(400, {"error": "bad request body"})
        if len(content.encode("utf-8")) > 2 * 1024 * 1024:
            return self._json(413, {"error": "too large"})
        real = os.path.realpath(path)
        if not (under_home(real) and os.path.isfile(real)):
            return self._json(404, {"error": "not a HOME file"})
        current = open(real, "rb").read()
        if sha12(current) != base_sha:
            return self._json(409, {"error": "file changed on disk", "sha": sha12(current)})
        if not content.endswith("\n"):
            content += "\n"
        data = content.encode("utf-8")
        with open(real, "wb") as f:
            f.write(data)
        return self._json(200, {"sha": sha12(data)})

    def _api_trash(self, length):
        # 選択したファイル/フォルダを macOS のゴミ箱(~/.Trash)へ移動(復元可)── permanent rm はしない
        # (owner 2026-07-14)。osascript の Finder delete は「正規ゴミ箱+Put Back」だが、background server から
        # 呼ぶと automation 権限(python→Finder)の GUI 承認待ちでハングする ── 直接 mv に一本化(TCC 不要・確実)。
        # ~/.Trash は Finder のゴミ箱そのものなので、そこへ入れれば Finder で見え・ドラッグで復元できる。
        # scope = HOME 配下の実在パスのみ・HOME 自体は不可。同名衝突は時刻付与で回避。
        req = self._read_body(length)
        if not req or not isinstance(req.get("paths"), list) or not req["paths"]:
            return self._json(400, {"error": "paths[] が要る"})
        home_real = os.path.realpath(HOME)
        reals = []
        for p in req["paths"]:
            real = os.path.realpath(os.path.expanduser(str(p)))
            if not (under_home(real) and os.path.exists(real)):
                return self._json(400, {"error": f"HOME 配下の実在パスでない: {p}"})
            if real == home_real:
                return self._json(400, {"error": "HOME 自体は消せない"})
            reals.append(real)
        trash = os.path.join(HOME, ".Trash")
        try:
            os.makedirs(trash, exist_ok=True)
            for real in reals:
                base = os.path.basename(real.rstrip("/")) or "item"
                dest = os.path.join(trash, base)
                if os.path.exists(dest):
                    dest = os.path.join(trash, f"{base} {int(time.time())}")
                shutil.move(real, dest)
        except Exception as e:
            return self._json(500, {"error": f"ゴミ箱へ移動できない: {e}"})
        return self._json(200, {"trashed": reals})

    def _api_delete(self, length):
        # 完全削除(ゴミ箱を経ず不可逆)── /api/trash と別口。VS Code の Delete Permanently 相当。
        # client 側で強い確認を出す前提。scope = HOME 配下の実在パスのみ・HOME 自体は不可。
        req = self._read_body(length)
        if not req or not isinstance(req.get("paths"), list) or not req["paths"]:
            return self._json(400, {"error": "paths[] が要る"})
        home_real = os.path.realpath(HOME)
        reals = []
        for p in req["paths"]:
            real = os.path.realpath(os.path.expanduser(str(p)))
            if not (under_home(real) and os.path.exists(real)):
                return self._json(400, {"error": f"HOME 配下の実在パスでない: {p}"})
            if real == home_real:
                return self._json(400, {"error": "HOME 自体は消せない"})
            reals.append(real)
        try:
            for real in reals:
                if os.path.isdir(real) and not os.path.islink(real):
                    shutil.rmtree(real)
                else:
                    os.remove(real)
        except Exception as e:
            return self._json(500, {"error": f"削除できない: {e}"})
        return self._json(200, {"deleted": reals})

    def _api_rename(self, length):
        # リネーム。newName にスラッシュを許す(VS Code 挙動)── `sub/name.md` は親 dir 基準の相対パスと
        # 解釈し別 dir へ移動する(rename でパス移動・owner 2026-07-14 裁定の機構 iii)。scope = HOME 配下・
        # 移動先 dir は実在必須・同名衝突は 409。
        req = self._read_body(length)
        if not req:
            return self._json(400, {"error": "bad request body"})
        new = str(req.get("newName", "")).strip()
        if not req.get("path") or not new or new in (".", "..") or new.endswith("/"):
            return self._json(400, {"error": "newName が不正"})
        real = os.path.realpath(os.path.expanduser(str(req["path"])))
        if not (under_home(real) and os.path.exists(real)):
            return self._json(400, {"error": "HOME 配下の実在パスでない"})
        dest = os.path.realpath(os.path.join(os.path.dirname(real), new))
        if not under_home(dest):
            return self._json(400, {"error": "移動先が HOME 配下でない"})
        if not os.path.isdir(os.path.dirname(dest)):
            return self._json(400, {"error": "移動先ディレクトリが存在しない"})
        if os.path.exists(dest):
            return self._json(409, {"error": "同名が既にある"})
        try:
            os.rename(real, dest)
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"path": dest, "name": os.path.basename(dest)})

    def _api_move(self, length):
        # src(ファイル/フォルダ)を destDir 直下へ basename を保って移動(ツリー内 drag&drop・cut/paste)。
        # scope = HOME 配下・destDir は実在ディレクトリ・自分自身/子への移動は拒否・同名衝突は 409。
        req = self._read_body(length)
        if not req or not req.get("src") or not req.get("destDir"):
            return self._json(400, {"error": "src と destDir が要る"})
        src = os.path.realpath(os.path.expanduser(str(req["src"])))
        ddir = os.path.realpath(os.path.expanduser(str(req["destDir"])))
        if not (under_home(src) and os.path.exists(src)):
            return self._json(400, {"error": "src が HOME 配下の実在パスでない"})
        if not (under_home(ddir) and os.path.isdir(ddir)):
            return self._json(400, {"error": "destDir が HOME 配下の実在ディレクトリでない"})
        if ddir == src or ddir.startswith(src + os.sep):
            return self._json(400, {"error": "自分自身/子孫へは移動できない"})
        dest = os.path.join(ddir, os.path.basename(src))
        if os.path.realpath(dest) == src:
            return self._json(200, {"path": src, "name": os.path.basename(src)})  # 同じ場所は no-op
        if os.path.exists(dest):
            return self._json(409, {"error": "移動先に同名がある"})
        try:
            shutil.move(src, dest)
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"path": dest, "name": os.path.basename(dest)})

    def _api_copy(self, length):
        # src を destDir 直下へコピー(⌘C→⌘V・複製)。name 指定があればその名で(複製時の "... copy")。
        # dir は再帰コピー。scope = HOME 配下・同名衝突は 409・自分の子へのコピーは拒否。
        req = self._read_body(length)
        if not req or not req.get("src") or not req.get("destDir"):
            return self._json(400, {"error": "src と destDir が要る"})
        src = os.path.realpath(os.path.expanduser(str(req["src"])))
        ddir = os.path.realpath(os.path.expanduser(str(req["destDir"])))
        if not (under_home(src) and os.path.exists(src)):
            return self._json(400, {"error": "src が HOME 配下の実在パスでない"})
        if not (under_home(ddir) and os.path.isdir(ddir)):
            return self._json(400, {"error": "destDir が HOME 配下の実在ディレクトリでない"})
        name = str(req.get("name") or os.path.basename(src)).strip()
        if not name or "/" in name or name in (".", ".."):
            return self._json(400, {"error": "name が不正"})
        dest = os.path.join(ddir, name)
        if os.path.isdir(src) and (ddir == src or ddir.startswith(src + os.sep)):
            return self._json(400, {"error": "自分自身/子孫へはコピーできない"})
        if os.path.exists(dest):
            return self._json(409, {"error": "コピー先に同名がある"})
        try:
            if os.path.isdir(src):
                shutil.copytree(src, dest)
            else:
                shutil.copy2(src, dest)
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"path": dest, "name": name})

    def _api_newentry(self, length):
        # 指定ディレクトリに空ファイル or フォルダを新規作成。scope = HOME 配下の実在ディレクトリ・同名衝突は 409。
        req = self._read_body(length)
        if not req:
            return self._json(400, {"error": "bad request body"})
        name = str(req.get("name", "")).strip()
        kind = req.get("kind", "file")
        if not req.get("dir") or not name or "/" in name or name in (".", ".."):
            return self._json(400, {"error": "name が不正(スラッシュ不可)"})
        rdir = os.path.realpath(os.path.expanduser(str(req["dir"])))
        if not (under_home(rdir) and os.path.isdir(rdir)):
            return self._json(400, {"error": "dir が HOME 配下の実在ディレクトリでない"})
        dest = os.path.join(rdir, name)
        if os.path.exists(dest):
            return self._json(409, {"error": "同名が既にある"})
        try:
            if kind == "dir":
                os.mkdir(dest)
            else:
                open(dest, "x").close()
        except Exception as e:
            return self._json(500, {"error": str(e)})
        return self._json(200, {"path": dest, "name": name, "kind": kind})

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
        if path == "/api/chatclear":
            return self._chatclear(length)
        if path == "/api/open":
            return self._api_open(length)
        if path == "/api/layoutreport":
            return self._api_layoutreport(length)
        if path == "/api/upload":
            return self._api_upload(length)
        if path == "/api/import":
            return self._api_import(length)
        if path == "/api/savefile":
            return self._api_savefile(length)
        if path == "/api/ivyignore":
            return self._api_ivyignore_save(length)
        if path == "/api/trash":
            return self._api_trash(length)
        if path == "/api/delete":
            return self._api_delete(length)
        if path == "/api/rename":
            return self._api_rename(length)
        if path == "/api/move":
            return self._api_move(length)
        if path == "/api/copy":
            return self._api_copy(length)
        if path == "/api/newentry":
            return self._api_newentry(length)
        return self._json(404, {"error": "unknown endpoint"})

if __name__ == "__main__":
    # single-instance: 既に :PORT が居れば静かに譲る。
    # serve.sh も LISTEN を見るが、python を直起動した時に traceback でなく1行で落ちるための保険。
    try:
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if getattr(e, "errno", None) in (48, 98):   # EADDRINUSE (macOS 48 / Linux 98)
            print(f":{PORT} は使用中 ── 既存 ivy-serve に譲って exit")
            sys.exit(0)
        raise
    atexit.register(TERM_MANAGER.shutdown)               # 二段 shutdown(SIGHUP→SIGTERM→SIGKILL)
    with httpd:
        print(f"ivy workbench serve at http://localhost:{PORT}/  root={ROOT}")
        httpd.serve_forever()
