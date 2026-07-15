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
#   GET  /ade                   ADE 全画面(_serve_workbench(mode="ade")── 注記面を出さず ADE のみで起動し
#                               window.IVY_ADE_ONLY を焼き込む。同一ページ内トグルは廃止 2026-07-11)
#   GET  /workbench.html        従来の全 repo workbench を毎リクエスト読んで返す(キャッシュしない・
#                               刺し層マーカーを strike-layer.js で、ADE 画面マーカー
#                               <!-- ivy:ade-screen --> を ade-screen.js で配信時展開)
#   GET  /api/scan              稼働中の localhost view server(.lavish/.ivy)を lsof で走査して集約
#                               (各 view に gen_ok = 刺し層が canonical と同世代か)
#   GET  /api/repos             HOME 配下 depth<=4 の repo(.git/.lavish/.ivy 持ち)と各 view の台帳
#                               (各 view に gen_ok 同上)
#   GET  /api/ls?path=<abs>     HOME 配下のディレクトリ一覧(隠しは .lavish/.ivy/.claude のみ表示)
#   GET  /api/file?path=<abs>   HOME 配下のテキストファイルを読む({"content","sha"}、2MB 上限)
#   GET  /api/treeevents?path=<dir>  SSE: その dir 直下の署名(name+mtime+size)を1s poll し変化で
#                               `event: change` を押す(Files ツリーのライブ反映・_api_viewevents の dir 版)
#   GET  /api/search?q=&scope=  scope(既定 HOME・HOME 配下のみ)を rg/grep で全文検索し
#                               [{path,line,text}] を返す(explorer の検索・上限200件・8秒)
#   GET  /api/pickfolder?start= macOS native の folder 選択(osascript choose folder)を出し、選んだ
#                               POSIX path を返す({"path"} / cancel は {"cancelled":true})
#   GET  /raw?path=<abs>        HOME 配下のファイルを生バイトで返す(画像等の静的配信)
#   GET  /vendor/monaco/<rest>  vendored Monaco(SKILL_DIR/vendor/monaco)の静的配信。no-build の
#                               AMD loader がここから editor 本体+worker を fetch する
#                               (traversal ガードつき・資産不在なら 404 で ADE は旧 diff レンダに fallback)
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
#   GET  /api/termstate         常設 claude 端末の状態 {"states": {name: 'working'|'waiting'}}。hook が書いた
#                               ~/.ivy-term-state/<name>.json を読むだけ(副作用ゼロ・生きた session 分のみ)──
#                               完了 glow の presence 口。claude 起動は claude --settings で hook を仕込む。
#   GET  /api/termws?name=<slug>&token=<t> WebSocket 端末。in-page xterm.js(VS Code/Cursor 設計)へ PTY を配る。
#                               認証(必須): loopback + 厳密 Origin/Host(localhost|127.0.0.1:PORT)+ 起動 token
#                               (window.__IVY_WS_TOKEN・欠落 Origin は 403)。分岐: name が ade-* = ADE 所有の
#                               tmux session に attach(従来経路・Task#8 まで延命)/ それ以外(main/ws-*)= de-tmux
#                               = in-process PTY registry(templates/terminal.py)── 0.29→~70 MB/s。wire = offset
#                               frame [>Q startOffset][payload] + client hello/ack(render credit)+ reset/exit 制御。
#                               name=main は ROOT の claude 常設 ── 新規確保時だけ login shell に `claude` を1回打鍵
#                               (既存 attach では投入しない=二重起動回避・reload は同じ claude process へ再接続)。
#                               &claude=1 で main 以外の workspace 端末も同じ初回1回 spawn(cwd 別 claude・逐次)。
#   GET  /api/term?name=<slug>  端末の tmux session を事前確保し attach 用 WS パス {"ws"} を返す(表示は /api/termws)
#   GET  /api/workspaces        宣言的 workspace 定義(.ivy/workspaces.json)を [{name,cwd,title?}] で返す。
#                               無ければ/不正なら {"workspaces":[]}(client は従来どおり main 1本にフォールバック)
#   GET  /api/agents            ivy-* の tmux 群を agent として一覧+状態(公式 claude agents --json →
#                               pane_title 分類(orca 移植)→ 3秒静穏、の3層)。ADE の背骨(2026-07-08)
#   GET  /api/agentdiff?name=   その agent の cwd の git diff(branch.<b>.base 基準の merge-base 比較・
#                               numstat+untracked+patch 200KB 上限)
#   GET  /api/xlsx?path=<abs>   .xlsx を表 JSON に(scripts/xlsx_to_json.py・stdlib パース・値のみ)
#   GET  /api/xlsxpdf?path=<abs>[&mode=check]  .xlsx を LibreOffice で PDF 化して返す(キャッシュつき。
#                               変換前に print 設定を矯正〔グリッド線+行列ヘッダ+幅フィット・force_print_layout〕
#                               → 印刷レイアウト由来の崩れを消し実エンジンの忠実度を残す。
#                               check は JSON {ok} だけ。soffice 不在/失敗 → 5xx で表描画に fallback)
#   GET  /api/xlsximg?path=<abs>[&page=<k>]  上の矯正 PDF を poppler で PNG 化(見た目モードの主経路)。
#                               引数なし=JSON {ok,pages}、page=k=そのページの PNG。<img width:100%> で
#                               ペイン幅へ確実同期(viewer の fit 依存を排す)。poppler 不在 → 501 で iframe に fallback
#   POST /api/agentspawn         {name,cwd,prompt,permission_mode,worktree} で Claude Code agent を
#                               tmux+ttyd に spawn(trust 事前承認・worktree は git worktree add)
#   POST /api/agentsend          {name,text} を agent へ(-l 送信・複数行は bracketed paste)。
#                               {name,keys:"Enter"等} = 生キー1つ(許可待ちへの面からの応答・whitelist)
#   POST /api/agentkill          {name,mode:interrupt|kill}
#   POST /api/orchestrate        {name(束の接頭),prompt,count 2-5,cwd,permission_mode} ── orca 核:
#                               1プロンプトを N 体へ fan-out(各自 worktree 隔離)
#   POST /api/agentmerge         {name} 勝者を base repo に squash で stage(commit は人間)
#   POST /api/agentcleanup       {name,force?} 敗者の worktree を preflight つきで除去(branch は残す)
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
#   GET/POST /api/ade/<rest>     ADE daemon(node ade/server.ts・127.0.0.1:8123)への proxy。
#                               POST には ~/.ivy-ade/endpoint.env の token を注入。daemon が落ちて
#                               いれば detached spawn で常駐化してから中継(orca production-launcher 相当)
#   GET  /file?src=<相対>       ROOT(=ivy skill dir)配下の実在 .md を読む {"content", "sha"}
#   POST /save                   同上の保存。sha256 先頭12桁の楽観ロック(古ければ 409)。
#   その他の GET/POST             super().do_GET()(cwd からの静的配信)/ 404
#
# ROOT = ivy skill dir(.ivy の親)。HOME = os.path.expanduser("~")。
# 書ける範囲の制限: /save は ROOT 配下に実在する .md のみ。/api/savefile は HOME 全体の実在テキスト
# ファイル(.md でもコードでも・owner 2026-07-13 で repo scope 撤廃)。どちらも新規作成しない。
import http.server, json, hashlib, os, sys, urllib.parse, urllib.request, urllib.error
import subprocess, re, base64, time, mimetypes, difflib, shutil, socket, glob, zipfile, signal, html as htmllib
import threading, pty, select, fcntl, termios, struct   # in-page xterm.js 端末の WS<->PTY ポンプ用
import secrets, hmac, atexit, shlex                     # de-tmux 端末の token 認証 + shutdown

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
# 完了 glow の配線: 常設 claude 端末を `claude --settings <TERM_HOOK_SETTINGS>` で起動すると、
# Claude Code の hook(UserPromptSubmit=働き出す / Stop=入力待ちに戻る / SessionStart)が
# TERM_STATE_DIR/<name>.json に {state} を書く(端末名は起動時に env IVY_TERM_NAME で注入)。
# /api/termstate がそれを読み、workbench が presence poll して waiting タブに glow を付ける。
TERM_HOOK_SETTINGS = os.path.join(TPL_DIR, "claude-hooks", "settings.json")
TERM_STATE_DIR = os.path.join(HOME, ".ivy-term-state")

# ── de-tmux 端末(in-process PTY registry・templates/terminal.py)──────────────
# 人間の workbench 端末(main / ws-*)は tmux attach(0.29 MB/s の隘路)を退役し、この module が
# PTY を直に持つ(ring + render-ACK + generation fence・plan detmux-terminal)。ADE worker 端末
# (ade-*)は daemon 所有の tmux のまま(Task#8 の ADE 退役で画面ごと消えるまで延命)── /api/termws
# は名前 prefix で分岐する。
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

def _is_ade_term(name):
    return name.startswith("ade-")                      # ADE 所有(daemon tmux)── de-tmux 対象外

# WS 認証(plan Security): 起動ごとの token + 厳密 Origin/Host。ページに window.__IVY_WS_TOKEN を注入。
WS_TOKEN = secrets.token_urlsafe(32)
EXPECTED_ORIGINS = {f"http://localhost:{PORT}", f"http://127.0.0.1:{PORT}"}
EXPECTED_HOSTS = {f"localhost:{PORT}", f"127.0.0.1:{PORT}"}

# lavish-axi の既定ポート(LAVISH_AXI_PORT 既定 4387・解析 = _dev/shell-analysis-2026-07-08.md)
LAVISH_PORT = int(os.environ.get("LAVISH_AXI_PORT", "4387"))
# 端末(ttyd)のポート帯。:8090=workbench・:8076=旧集約 home・:8077〜:8082=各 repo view server と重ねない
TERM_PORT_BASE = 8091

# ADE daemon(orca 移植の台帳・node ade/server.ts)。ttyd 帯(8091〜)と離す
ADE_PORT = int(os.environ.get("ADE_PORT", "8123"))
ADE_HOME = os.path.expanduser("~/.ivy-ade")

def port_listening(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.2)
    try:
        return s.connect_ex(("127.0.0.1", port)) == 0
    finally:
        s.close()

TMUX = shutil.which("tmux") or "/opt/homebrew/bin/tmux"

def tmux_panes():
    """ivy-* セッションの一括観測(1コマンド・\t 区切り)。display-message の silent-fail を避け、
    list-panes -a を唯一の観測点にする(tmux 実測 2026-07-08)。"""
    try:
        out = subprocess.run([TMUX, "list-panes", "-a", "-F",
                              "#{session_name}\t#{pane_current_path}\t#{pane_current_command}\t#{pane_pid}\t#{pane_title}\t#{window_activity}"],
                             capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return []
    rows = []
    for line in out.splitlines():
        f = line.split("\t")
        if len(f) >= 6 and f[0].startswith("ivy-"):
            rows.append({"session": f[0], "name": f[0][4:], "cwd": f[1], "cmd": f[2],
                         "pid": f[3], "title": f[4], "activity": int(f[5] or 0)})
    return rows

# orca の detectAgentStatusFromTitle の移植(shared/agent-detection.ts・解析 2026-07-08)。
# Claude Code: タイトル先頭「✳」=idle・点字スピナー(U+2800-28FF)=working・「. 」=working・「* 」=idle。
_SHELLS = {"bash", "zsh", "sh", "fish", "pwsh", "powershell", "nu", "cmd"}

def classify_title(title):
    if not title:
        return None
    t = title.strip()
    if t.startswith("✳"):
        return "idle"
    if any(0x2800 <= ord(c) <= 0x28FF for c in t):
        return "working"
    if title.startswith(". "):
        return "working"
    if title.startswith("* "):
        return "idle"
    low = t.lower()
    if any(k in low for k in ("action required", "permission", "waiting")):
        return "permission"
    if re.search(r"(?<![\w./\\-])(ready|idle|done)(?![\w-])", low):
        return "idle"
    if re.search(r"(?<![\w./\\-])(working|thinking|running)(?![\w-])", low):
        return "working"
    return None

def claude_agents_json():
    """公式の状態 API(claude agents --json)。{realpath(cwd): {"status","name","pid"}} に整形。"""
    claude = shutil.which("claude") or os.path.expanduser("~/.local/bin/claude")
    try:
        out = subprocess.run([claude, "agents", "--json"], capture_output=True, text=True, timeout=10).stdout
        data = json.loads(out or "[]")
    except Exception:
        return {}
    m = {}
    for a in data:
        try:
            m[os.path.realpath(a.get("cwd", ""))] = {"status": a.get("status") or a.get("state") or "",
                                                     "name": a.get("name", ""), "pid": a.get("pid")}
        except Exception:
            continue
    return m

def make_worktree(repo, name):
    """agent 用の worktree を作る(orca 解析 2026-07-08 の逐語 git 列):
    base 探索(origin/HEAD→origin/main→origin/master→main→master)→ --no-track -b → branch.base 焼き込み。
    置き場 = ~/ivy-worktrees/<repo名>/<name>。(path, err) を返す。"""
    def git(*args, cwd=repo, timeout=180):
        return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=timeout)
    if git("rev-parse", "--is-inside-work-tree").returncode != 0:
        return None, "cwd が git repo でない(worktree オプションは repo でのみ使える)"
    base = None
    # 現在 checkout 中の branch を最優先(2026-07-08 是正)── fan-out は「今居る枝から分けて
    # 比較後に戻す」が意味論なので、base=merge 先=現 HEAD。origin/HEAD 優先(orca 逐語)は
    # remote が stale なローカル主体 repo で1ヶ月前の木を配る事故になった(worktree 自走テスト実測)。
    r = git("symbolic-ref", "--quiet", "HEAD")
    if r.returncode == 0 and git("rev-parse", "--verify", r.stdout.strip()).returncode == 0:
        base = r.stdout.strip()
    if base is None:
        r = git("symbolic-ref", "--quiet", "refs/remotes/origin/HEAD")
        if r.returncode == 0 and git("rev-parse", "--verify", r.stdout.strip()).returncode == 0:
            base = r.stdout.strip()
    if base is None:
        for cand in ("refs/remotes/origin/main", "refs/remotes/origin/master", "refs/heads/main", "refs/heads/master"):
            if git("rev-parse", "--verify", cand).returncode == 0:
                base = cand
                break
    if base is None:
        return None, "base branch を特定できない(origin/HEAD・main・master が無い)"
    branch, n = f"ivy/{name}", 1
    while git("rev-parse", "--verify", f"refs/heads/{branch}").returncode == 0:
        n += 1
        if n > 20:
            return None, "branch 名の空きが無い(ivy/<name>-20 まで使用済み)"
        branch = f"ivy/{name}-{n}"
    wt = os.path.join(HOME, "ivy-worktrees", os.path.basename(repo), name if n == 1 else f"{name}-{n}")
    os.makedirs(os.path.dirname(wt), exist_ok=True)
    r = git("worktree", "add", "--no-track", "-b", branch, wt, base)
    if r.returncode != 0:
        return None, f"worktree add 失敗: {(r.stderr or '').strip()[:200]}"
    git("config", "--local", "--replace-all", f"branch.{branch}.base", base, cwd=wt)
    return wt, None

def term_registry():
    """生きている ttyd 端末の {name: port}。状態ファイルを持たず、プロセスの実在から毎回再構成する
    (server 再起動で台帳が飛んでも端末は tmux に生きている ── stateless の原則)。"""
    reg = {}
    try:
        out = subprocess.run(["pgrep", "-fl", "ttyd"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return reg
    for line in out.splitlines():
        m = re.search(r"-p (\d+).*ivy-([a-z0-9_-]+)", line)
        if m:
            reg[m.group(2)] = int(m.group(1))
    return reg

def reap_dead_ttyd():
    """tmux session が死んだ ttyd を落として端末ポート枠(8091-8099)を回収する。ttyd を立てる
    側で毎回突合する自己修復 ── どの cleanup 経路が ttyd を落とし損ねても枠が詰まらない
    (bugs/2026-07-10 ttyd-port-pool)。返り値 = 回収した port 数。"""
    reaped = 0
    try:
        out = subprocess.run(["pgrep", "-fl", "ttyd"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return reaped
    for line in out.splitlines():
        m = re.match(r"\s*(\d+)\s+.*-s ivy-([a-z0-9_-]+)", line)
        if not m:
            continue
        pid, name = int(m.group(1)), m.group(2)
        alive = subprocess.run([TMUX, "has-session", "-t", f"=ivy-{name}"],
                               capture_output=True, timeout=5).returncode == 0
        if alive:
            continue
        try:
            os.kill(pid, signal.SIGTERM)
            reaped += 1
        except ProcessLookupError:
            pass
    return reaped

# ── in-page xterm.js 端末の WebSocket 層 ──────────────────────────────────
# 旧構造(ttyd + 別オリジン iframe)を捨て、xterm.js を workbench が in-page で所有する
# (VS Code / Cursor と同じ設計)。ここは view の配送口。ThreadingHTTPServer なので接続ごとに1スレッド。
# ade-* 端末は依然 tmux session に attach(ADE 所有・_pty_pump ── 接続スレッドが WS→PTY・子が PTY→WS)。
# main/ws-* は de-tmux(templates/terminal.py の TerminalManager・_term_pump ── offset frame + render-ACK)。
# ws_frame/ws_read_frame/ws_accept は両経路が共用する低層。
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

    def _serve_workbench(self, scope=None, mode=None):
        # scope = {"name","path"} ── /<repo名> で入った時。workbench に焼き込み、repo セレクトを封じる。
        # mode = "ade" ── /ade で入った時。IVY(注記)面を出さず ADE 全画面で起動しトグルを消す。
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
        # ADE 画面も canonical 単一ソース群から配信時展開(strike-layer と同型)。
        # 連結順: ade-icons.js(lucide vendoring)→ ade-screen-*.js(名前順)。
        # workbench.html には <!-- ivy:ade-screen --> マーカーだけ置く。
        tpl_dir = TPL_DIR
        ade_parts = [os.path.join(tpl_dir, "ade-icons.js")]
        try:
            ade_parts += sorted(os.path.join(tpl_dir, f) for f in os.listdir(tpl_dir)
                                if f.startswith("ade-screen-") and f.endswith(".js"))
        except OSError:
            pass
        ade_js = ""
        for p in ade_parts:
            try:
                with open(p, "r", encoding="utf-8") as f:
                    ade_js += "\n/* == %s == */\n" % os.path.basename(p) + f.read()
            except OSError:
                continue
        if ade_js:
            html = data.decode("utf-8")
            ade_repl = "<!-- ivy:ade-screen -->\n<script>\n%s</script>\n<!-- /ivy:ade-screen -->" % ade_js
            html = re.sub(r"<!-- ivy:ade-screen[^>]*-->.*?<!-- /ivy:ade-screen -->",
                          lambda _: ade_repl, html, flags=re.S)
            data = html.encode("utf-8")
        # in-page 端末(xterm.js)も canonical 単一ソースから配信時展開(strike-layer と同型)。
        # workbench の term タブと ADE の terminal ペインが共用する window.IvyTerm を1回だけ定義。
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
        if mode == "ade":
            inj += "<script>window.IVY_ADE_ONLY = true;</script>"
        if inj:
            html = data.decode("utf-8")
            html = html.replace("<body>", "<body>\n" + inj, 1)
            data = html.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _serve_index(self):
        # GET / = 索引(owner 2026-07-09: root は「いま立っている全部を確認できる場所」)。
        # repo 固定の workbench は /<repo名>。従来の全画面は /workbench.html に残る。
        repos = find_repos()
        servers = scan_servers()
        ade_terms = []
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{ADE_PORT}/state")
            with urllib.request.urlopen(req, timeout=2) as r:
                st = json.loads(r.read().decode("utf-8"))
                ade_terms = st.get("terminals", [])
        except Exception:
            pass
        by_port = {}
        for s in servers:
            for v in s.get("views", []):
                by_port.setdefault(s.get("port"), []).append(v)
        # worker は「repoRoot の最長一致 repo」にだけ数える ── 入れ子 repo(例: ~/.claude の中の
        # skills/ivy)で親カードに二重計上されるのを防ぐ(owner 2026-07-10「.claude の worker って誰だ」)。
        def _worker_repo(t2):
            rr = t2.get("repoRoot", "")
            best = None
            for rp2 in repos:
                p2 = rp2["path"].rstrip("/")
                if rr == p2 or rr.startswith(p2 + "/"):
                    if best is None or len(p2) > len(best):
                        best = p2
            return best
        worker_home = {}
        for t2 in ade_terms:
            b = _worker_repo(t2)
            if b:
                worker_home.setdefault(b, []).append(t2)
        rows = []
        for rp in repos:
            name = os.path.basename(rp["path"])
            views = rp.get("views", [])
            workers = worker_home.get(rp["path"].rstrip("/"), [])
            # view 0 の repo は出さない(owner 2026-07-09)── worker が走っている repo だけ例外で残す
            if not views and not workers:
                continue
            live = sum(1 for v in views if v.get("url"))
            rows.append((name, rp["path"], len(views), len(workers), live))
        rows.sort(key=lambda r: (-(r[4] * 100 + r[2] + r[3]), r[0]))
        def _chip(label, val, cls):
            return f'<span class="chip {cls}">{htmllib.escape(label)}<b>{val}</b></span>'
        def _pth(p):
            # HOME を ~ に畳んでから、なお長ければ頭を省略(worktree 名など末尾の判別情報を残す)
            disp = ("~" + p[len(HOME):]) if p.startswith(HOME) else p
            if len(disp) > 44:
                disp = "…" + disp[-42:]
            return f'<span class="pth" title="{htmllib.escape(p)}">{htmllib.escape(disp)}</span>'
        items = "".join(
            f'<a class="card{" live" if lv else ""}" href="/{htmllib.escape(n)}">'
            f'<div class="ct"><span class="nm">{htmllib.escape(n)}</span>'
            f'{"<span class=dot title=live></span>" if lv else ""}</div>'
            f'{_pth(p2)}'
            f'<div class="meta">{_chip("view", nv, "")}'
            f'{_chip("worker", nw, "work" if nw else "")}</div></a>'
            for n, p2, nv, nw, lv in rows)
        def _srv_row(s):
            d = s.get("dir", "")
            tail = f'<span class="sd">{htmllib.escape(d)}</span>' if d else ""
            return (f'<div class="srv"><span class="port">:{s.get("port")}</span>'
                    f'<span class="sv">{len(s.get("views", []))} views</span>{tail}</div>')
        live = "".join(_srv_row(s) for s in servers)
        page = ("<!doctype html><meta charset='utf-8'><title>ivy ── index</title>"
                "<style>"
                ":root{--ink:#1a1c23;--muted:#596270;--faint:#8a919c;--line:#e7e9ee;--bg:#f5f6f8;--card:#fff;"
                "--accent:#4c6ef5;--accent-soft:rgba(76,110,245,.1);--ok:#16a34a;--warn:#d97706;"
                "--mono:ui-monospace,'SF Mono',Menlo,Consolas,monospace;--ease:cubic-bezier(.2,.6,.2,1)}"
                "*{box-sizing:border-box}"
                "body{font-family:-apple-system,BlinkMacSystemFont,'Hiragino Kaku Gothic ProN','Noto Sans JP',sans-serif;"
                "max-width:1000px;margin:0 auto;padding:52px 28px 80px;color:var(--ink);background:var(--bg);"
                "line-height:1.5;-webkit-font-smoothing:antialiased}"
                ".brand{display:flex;align-items:baseline;gap:12px;margin:0 0 3px}"
                ".brand .logo{font-size:23px;font-weight:800;letter-spacing:-.02em}"
                ".brand .logo .a{color:var(--accent)}"
                ".brand .kick{font-size:13px;color:var(--muted);font-weight:500}"
                ".note{font-size:13.5px;color:var(--muted);margin:0 0 30px;line-height:1.6}"
                ".note a{color:var(--accent);text-decoration:none} .note a:hover{text-decoration:underline}"
                ".eyebrow{font-size:12px;font-weight:700;color:var(--muted);text-transform:uppercase;letter-spacing:.9px;margin:0 0 12px}"
                ".grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(268px,1fr));gap:12px}"
                ".card{display:flex;flex-direction:column;gap:8px;border:1px solid var(--line);border-radius:13px;"
                "padding:15px 16px 13px;text-decoration:none;color:inherit;background:var(--card);"
                "box-shadow:0 1px 2px rgba(18,24,40,.04);transition:transform .16s var(--ease),box-shadow .16s var(--ease),border-color .16s var(--ease)}"
                ".card:hover{transform:translateY(-2px);box-shadow:0 10px 26px rgba(18,24,40,.1);border-color:var(--faint)}"
                ".ct{display:flex;align-items:center;gap:8px}"
                ".nm{font-size:14.5px;font-weight:650;letter-spacing:-.01em;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
                ".pth{font-size:12.5px;color:var(--muted);font-family:var(--mono);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
                ".meta{display:flex;gap:6px;margin-top:2px}"
                ".chip{display:inline-flex;align-items:center;gap:5px;font-size:12.5px;color:var(--muted);"
                "background:var(--bg);border:1px solid var(--line);border-radius:999px;padding:2px 9px;font-weight:500}"
                ".chip b{font-weight:700;color:var(--ink);font-family:var(--mono)}"
                ".chip.work{background:rgba(217,119,6,.09);border-color:rgba(217,119,6,.28);color:var(--warn)}"
                ".chip.work b{color:var(--warn)}"
                ".dot{width:8px;height:8px;border-radius:50%;background:var(--ok);margin-left:auto;flex:0 0 auto;"
                "box-shadow:0 0 0 0 rgba(22,163,74,.5);animation:pulse 2s var(--ease) infinite}"
                "@keyframes pulse{0%{box-shadow:0 0 0 0 rgba(22,163,74,.45)}70%{box-shadow:0 0 0 6px rgba(22,163,74,0)}100%{box-shadow:0 0 0 0 rgba(22,163,74,0)}}"
                # 起動している repo は accent の縁で立たせる(owner 2026-07-09)
                ".card.live{border-color:rgba(76,110,245,.4);box-shadow:0 0 0 1px var(--accent-soft),0 1px 3px rgba(18,24,40,.05)}"
                ".card.live:hover{box-shadow:0 0 0 1px var(--accent-soft),0 10px 26px rgba(18,24,40,.11)}"
                ".srvs{display:flex;flex-direction:column;gap:1px;border:1px solid var(--line);border-radius:11px;overflow:hidden;background:var(--card)}"
                ".srv{display:flex;align-items:center;gap:12px;padding:9px 14px;font-size:12.5px;border-top:1px solid var(--line)}"
                ".srv:first-child{border-top:0}"
                ".srv .port{font-family:var(--mono);font-weight:700;color:var(--accent);min-width:60px}"
                ".srv .sv{color:var(--ink)} .srv .sd{color:var(--muted);font-family:var(--mono);font-size:12.5px;"
                "overflow:hidden;text-overflow:ellipsis;white-space:nowrap;margin-left:auto}"
                ".empty{padding:14px;color:var(--muted);font-size:12.5px;text-align:center}"
                ".ade-hero{display:flex;align-items:center;gap:11px;border:1px solid rgba(76,110,245,.4);"
                "background:var(--accent-soft);border-radius:13px;padding:14px 18px;text-decoration:none;color:var(--ink);"
                "margin:0 0 28px;font-size:14px;transition:transform .16s var(--ease),box-shadow .16s var(--ease)}"
                ".ade-hero:hover{transform:translateY(-2px);box-shadow:0 10px 26px rgba(18,24,40,.1)}"
                ".ade-hero b{font-weight:800;letter-spacing:-.01em}"
                ".ade-hero .sub{color:var(--muted);font-size:13px}"
                ".ade-hero .n{margin-left:auto;font-family:var(--mono);font-weight:700;color:var(--accent);"
                "background:var(--card);border:1px solid rgba(76,110,245,.3);border-radius:999px;padding:2px 11px;font-size:12.5px}"
                "</style>"
                "<div class='brand'><span class='logo'>iv<span class='a'>y</span></span>"
                "<span class='kick'>いま立っているもの</span></div>"
                "<div class='note'>repo を開く = <code style='font-family:var(--mono)'>/&lt;repo名&gt;</code>"
                "(その repo に固定・変更は URL でだけ)。従来の全画面は <a href='/workbench.html'>/workbench.html</a>。</div>"
                f"<a class='ade-hero' href='/ade'><b>ADE</b>"
                f"<span class='sub'>全 workspace の worker を1画面で走らせる・確認する</span>"
                f"<span class='n'>{len(ade_terms)} 稼働</span></a>"
                f"<div class='grid'>{items}</div>"
                f"<div class='eyebrow' style='margin-top:36px'>live view servers</div>"
                f"<div class='srvs'>{live or '<div class=empty>なし</div>'}</div>")
        data = page.encode("utf-8")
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
            # 隠しファイルも全部見せる(owner 2026-07-13「.claude 等のエンジニア側が見えない・全部見えるように」)。
            full = os.path.join(real, name)
            try:
                mtime = os.stat(full).st_mtime
            except OSError:
                mtime = 0.0
            entries.append({"name": name, "dir": os.path.isdir(full), "mtime": mtime})
        # 並び: フォルダ先頭 → 各群を更新日時の新しい順(owner 2026-07-15「更新日付が新しい順」)。
        # 純粋な日付混在(dir/file 混ぜ)より tree の可読性を優先しフォルダは先頭に束ねる。
        entries.sort(key=lambda e: (not e["dir"], -e["mtime"]))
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
        return self._json(200, {"path": real, "size": size, "sha": sha12(data),
                                "content": data.decode("utf-8", errors="replace")})

    def _api_search(self, qs):
        # explorer の全文検索 ── scope(既定 HOME・HOME 配下のみ許可)を rg があれば rg、無ければ
        # grep で走査し [{path,line,text}] を返す。上限200件・8秒・大ファイル/バイナリは除外。
        q = (qs.get("q", [""])[0] or "").strip()
        if not q:
            return self._json(200, {"matches": []})
        scope = qs.get("scope", [HOME])[0]
        root = os.path.realpath(scope)
        if not (under_home(root) and os.path.isdir(root)):
            root = HOME
        rg = shutil.which("rg")
        if rg:
            cmd = [rg, "--line-number", "--no-heading", "--color", "never", "-i",
                   "--max-count", "20", "--max-filesize", "1M",
                   "-g", "!.git", "-g", "!node_modules", "-g", "!*.seen.html",
                   "--", q, root]
        else:
            cmd = ["grep", "-rniI", "--max-count=20",
                   "--exclude-dir=.git", "--exclude-dir=node_modules", "--", q, root]
        try:
            out = subprocess.run(cmd, capture_output=True, text=True, timeout=8).stdout
        except Exception as e:
            return self._json(200, {"matches": [], "error": str(e)})
        matches = []
        for line in out.splitlines():
            parts = line.split(":", 2)
            if len(parts) < 3:
                continue
            p, ln, text = parts
            rp = os.path.realpath(p)
            if not under_home(rp):
                continue
            matches.append({"path": rp, "line": int(ln) if ln.isdigit() else 0,
                            "text": text.strip()[:240]})
            if len(matches) >= 200:
                break
        return self._json(200, {"matches": matches, "scope": root})

    def _api_pickfolder(self, qs):
        # macOS native の folder 選択(osascript choose folder)── ADE の自前ブラウザでなく OS の Finder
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

    # ── ADE proxy ──
    # daemon は session を跨いで生きる常駐(view server と同格)。落ちていれば detached で
    # 立て直してから中継する ── orca の production-launcher(fork+unref)の翻訳。
    # 注意: strikes watcher の「nohup 切り離し禁止」は exit=通知 パターンの話で、
    # 常駐 server には当たらない(ivy-serve 自身と同じ扱い)。
    def _ade_token(self):
        try:
            for line in open(os.path.join(ADE_HOME, "endpoint.env"), encoding="utf-8"):
                if line.startswith("ORCA_AGENT_HOOK_TOKEN="):
                    return line.strip().split("=", 1)[1]
        except OSError:
            pass
        return None

    def _ensure_ade_daemon(self):
        if port_listening(ADE_PORT):
            return True
        os.makedirs(ADE_HOME, exist_ok=True)
        log = open(os.path.join(ADE_HOME, "daemon.log"), "ab")
        subprocess.Popen(
            ["node", os.path.join(ROOT, "ade", "server.ts")],
            stdout=log, stderr=log, stdin=subprocess.DEVNULL,
            start_new_session=True, cwd=ROOT,
        )
        for _ in range(30):
            time.sleep(0.2)
            if port_listening(ADE_PORT):
                return True
        return False

    def _ade_proxy(self, rest, body=None):
        if not self._ensure_ade_daemon():
            return self._json(502, {"error": "ADE daemon が起動できない(~/.ivy-ade/daemon.log を見る)"})
        url = f"http://127.0.0.1:{ADE_PORT}/{rest}"
        headers = {"Content-Type": "application/json"}
        if body is not None:
            token = self._ade_token()
            if token:
                headers["X-ADE-Token"] = token
        req = urllib.request.Request(url, data=body, headers=headers,
                                     method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read()
                self.send_response(r.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)
        except urllib.error.HTTPError as e:
            data = e.read()
            self.send_response(e.code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            self._json(502, {"error": f"ADE proxy failure: {e}"})

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)

        if parsed.path.startswith("/api/ade/"):
            rest = parsed.path[len("/api/ade/"):]
            if parsed.query:
                rest += "?" + parsed.query
            return self._ade_proxy(rest)
        if parsed.path == "/":
            # index(repo カード一覧)は退役(owner 2026-07-13「この画面もう要らない」)── 全 repo は
            # workbench から辿れ(~ ホーム全体 / Finder / Files)、ADE も統合済み。/ は workbench に直行。
            return self._serve_workbench()
        if parsed.path == "/ade":
            # ADE は全 workspace 横断の独立面(注記=IVY 面とは別 URL・トグル無し)。
            return self._serve_workbench(mode="ade")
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
        if parsed.path == "/api/termstate":
            return self._api_termstate()
        if parsed.path == "/api/termws":
            return self._api_termws(qs)
        if parsed.path == "/api/term":
            return self._api_term(qs)
        if parsed.path == "/api/workspaces":
            return self._api_workspaces()
        if parsed.path == "/api/agents":
            return self._api_agents()
        if parsed.path == "/api/agentdiff":
            return self._api_agentdiff(qs)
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

    def _api_termstate(self):
        # 完了 glow の presence 口 ── TERM_STATE_DIR/<name>.json 群を読み {name: 'working'|'waiting'} を返す。
        # 副作用ゼロ(read only ── file を消さない・session を立てない)。workbench が数秒間隔で軽く poll する。
        # 生きた ivy-<name> session に対応する state だけ返す(殺した端末の亡霊 state file は無視 ── 見えなく
        # なるだけで file は残す)。24h より古い state(mtime)も脱落扱いにする。
        # 生きている端末 = ADE の tmux pane ∪ de-tmux registry(人間端末 main/ws-*)。どちらの真実にも
        # 居ない名前(殺した端末)の亡霊 state file は出さない。
        live = {r["name"] for r in tmux_panes()} | set(TERM_MANAGER.live_names())
        out = {}
        now = time.time()
        try:
            names = os.listdir(TERM_STATE_DIR)
        except Exception:
            names = []
        for fn in names:
            if not fn.endswith(".json"):
                continue
            name = fn[:-5]
            if name not in live:
                continue                                # 亡霊(session が無い)は出さない
            fp = os.path.join(TERM_STATE_DIR, fn)
            try:
                if now - os.path.getmtime(fp) > 86400:  # 24h 以上更新なし = stale(古い state を glow に出さない)
                    continue
                st = json.load(open(fp, encoding="utf-8")).get("state")
            except Exception:
                continue
            if st in ("working", "waiting"):
                out[name] = st
        return self._json(200, {"states": out})

    def _ensure_term(self, name, cwd=None, spawn_claude=False):
        """端末の真実 = tmux session(ivy-<name>)を冪等に確保し、view の口(WS パス)を (path, err) で返す。
        表示は workbench の in-page xterm.js が /api/termws?name= で attach する ── 旧 ttyd + 別オリジン
        iframe を退役(2026-07-14)。設計は orca の host-owned 原則の tmux 翻訳のまま: 真実は tmux・
        browser は stateless(タブを閉じても・server を再起動しても process と scrollback は tmux に生きる)。
        detached 作成は -x 200 -y 50(既定 80x24 は detached の TUI agent 表示を壊す)。client attach 時は
        window-size latest で実寸へ追従する(旧: 固定 220x50 と iframe 実寸のズレが折り返し再描画=チカチカの主因)。"""
        tmux = shutil.which("tmux") or "/opt/homebrew/bin/tmux"
        if not os.path.isfile(tmux):
            return None, (501, "tmux が無い(brew install tmux)")
        # claude 常設(name=='main')の二重起動回避 ── session を新規作成する時だけ後で claude を投入する。
        # attach 前に存在を確定させておく(new-session -Ad は作成/attach を区別しないため)。
        existed = subprocess.run([tmux, "has-session", "-t", f"=ivy-{name}"],
                                 capture_output=True, timeout=5).returncode == 0
        # 真実(tmux session)を接続前に確定させる ── -Ad = あれば付かず、なければ detached で作る(冪等)
        cmd = [tmux, "new-session", "-Ad", "-x", "200", "-y", "50", "-s", f"ivy-{name}"]
        if cwd:
            cmd += ["-c", cwd]
        try:
            subprocess.run(cmd, capture_output=True, timeout=10, cwd=ROOT)
        except Exception:
            return None, (502, "tmux session を作れない")
        # attach した client の実寸へ window を追従させる ── in-page xterm の fit が /api/termws 経由で
        # 送る resize が PTY winsize を変え、tmux が window を追う。固定サイズ由来のチカチカを断つ。
        subprocess.run([tmux, "set-option", "-t", f"ivy-{name}", "window-size", "latest"],
                       capture_output=True, timeout=5, cwd=ROOT)
        # mouse on ── in-page xterm でも screen は tmux が全画面で握る(pane は scroll region で grid 固定 ──
        # xterm 自前 scrollback には溜まらない: 実測 baseY=0)。wheel を copy-mode に入れて履歴を辿れるように
        # する(session 単位で付ける ── 利用者の ~/.tmux.conf は触らない)。
        subprocess.run([tmux, "set-option", "-t", f"ivy-{name}", "mouse", "on"],
                       capture_output=True, timeout=5, cwd=ROOT)
        # 選択ハイライトを控えめに ── tmux 既定 mode-style は bg=yellow で、選択が残るとスクロール中に
        # 画面が黄色まみれに見える(owner 2026-07-14)。dim な青反転にして刺激を下げる。
        subprocess.run([tmux, "set-option", "-t", f"ivy-{name}", "mode-style", "bg=colour24,fg=colour231"],
                       capture_output=True, timeout=5, cwd=ROOT)
        # 選択確定を pbcopy に流し、ブラウザと同じ macOS クリップボードへ(set-clipboard on は OSC52 経路も開く)。
        subprocess.run([tmux, "set-option", "-t", f"ivy-{name}", "set-clipboard", "on"],
                       capture_output=True, timeout=5, cwd=ROOT)
        # copy-pipe(no-clear ではない): pbcopy へ流した後に選択ハイライトを消す・copy-mode は抜けない。
        # no-clear は「選択が残って黄色まみれ・スクロールしても消えない」の主因だった(owner 2026-07-14)。
        # and-cancel は copy-mode を抜けて live へ飛び scroll 位置を失う(owner 2026-07-11)── copy-mode に
        # 留まりつつ選択だけ消す copy-pipe が両立解。純粋な wheel スクロールは既定どおり選択を作らない。
        for tbl in ("copy-mode", "copy-mode-vi"):
            subprocess.run([tmux, "bind-key", "-T", tbl, "MouseDragEnd1Pane",
                            "send-keys", "-X", "copy-pipe", "pbcopy"],
                           capture_output=True, timeout=5, cwd=ROOT)
        # claude 常設: tmux session(ivy-<name>)を初めて確保した時だけ `claude` を1回投入する。対象は
        #   - name=='main': ROOT の常設 claude 端末(Phase 0)。
        #   - spawn_claude=True: 宣言的 workspace 端末(Phase 2)── /api/termws?claude=1 で client が要求する。
        #     session は上の new-session -Ad で cwd(-c)込みで作られているので、claude はその cwd で立ち上がる。
        # ADE runtime が worker の tmux へ `claude --settings … --permission-mode … --model …` を send-keys するのと
        # 同型 ── こちらは非 worktree・worker hook 無しの常設版なので素の `claude`(無指定)。既存 session への
        # attach では投入しない(existed=True → 二重起動回避)。リロードは生きている同じ claude session に再接続する。
        # 一斉 spawn は避け、client(workbench)が workspace を1つ mount してから次を開く逐次で駆動する。
        # 端末ターゲットは "=ivy-<name>:"(exact-match + 末尾コロン=session 形)── tmux 3.7 では pane を取る
        # コマンド(send-keys / display-message)に対し "=ivy-<name>"(コロン無し)が「can't find pane」で解決
        # できず claude 投入が黙って失敗する。has-session は session ターゲットなのでコロン無しの "=" で効く。
        term_t = f"=ivy-{name}:"
        if (name == "main" or spawn_claude) and not existed:
            cur = subprocess.run([tmux, "display-message", "-p", "-t", term_t,
                                  "#{pane_current_command}"], capture_output=True, text=True,
                                 timeout=5, cwd=ROOT).stdout.strip()
            if cur in ("", "zsh", "bash", "sh", "fish"):     # 素のシェルの時だけ(claude on claude を避ける)
                # 完了 glow の hook つき claude を投入する ── IVY_TERM_NAME を env で前置き(hook が端末名を
                # 知り <name>.json を書く)。--settings は追加マージなので trust/permission は変えない(素の対話
                # claude のまま状態だけ報告)。hook 束が無ければ従来どおり素の `claude`(glow 無しで劣化しない)。
                if os.path.isfile(TERM_HOOK_SETTINGS):
                    import shlex
                    cmdline = f"IVY_TERM_NAME={shlex.quote(name)} claude --settings {shlex.quote(TERM_HOOK_SETTINGS)}"
                    subprocess.run([tmux, "send-keys", "-t", term_t, "-l", cmdline],
                                   capture_output=True, timeout=5, cwd=ROOT)
                    subprocess.run([tmux, "send-keys", "-t", term_t, "Enter"],
                                   capture_output=True, timeout=5, cwd=ROOT)
                else:
                    subprocess.run([tmux, "send-keys", "-t", term_t, "claude", "Enter"],
                                   capture_output=True, timeout=5, cwd=ROOT)
        return f"/api/termws?name={name}", None

    def _api_term(self, qs):
        # 端末の真実(tmux session)を確保し、in-page xterm.js が attach する WS パスを返す(表示は
        # /api/termws)。旧 ttyd + iframe を退役(2026-07-14)── WS ハンドラ自身も接続時に _ensure_term
        # を呼ぶので、この口は「事前確保して ws パスを得たい」呼び手向け(frontend は直接 WS を開ける)。
        name = qs.get("name", ["main"])[0]
        if not re.fullmatch(r"[a-z0-9_-]{1,24}", name):
            return self._json(400, {"error": "端末名は [a-z0-9_-]{1,24}"})
        # cwd 指定(ADE の worktree 追加シェル ── orca の Terminal 2)。新規作成時のみ効く。
        cwd = qs.get("cwd", [None])[0]
        if cwd:
            cwd = os.path.realpath(os.path.expanduser(cwd))
            if not (under_home(cwd) and os.path.isdir(cwd)):
                return self._json(400, {"error": "cwd が HOME 配下の実在ディレクトリでない"})
        spawn_claude = qs.get("claude", ["0"])[0] in ("1", "true")   # workspace 端末の初回1回 claude spawn
        ws, err = self._ensure_term(name, cwd=cwd, spawn_claude=spawn_claude)
        if err:
            return self._json(err[0], {"error": err[1]})
        return self._json(200, {"name": name, "ws": ws})

    def _api_workspaces(self):
        # 宣言的 workspace 定義(.ivy/workspaces.json)を [{name, cwd, title?}] で返す(cwd = 検証済み絶対パス)。
        # 無ければ/不正なら [] を返し、client は従来どおり main 1本にフォールバックする(黙って壊れない)。
        # cwd は HOME 配下の実在ディレクトリのみ通す(既存 under_home の流儀)。name は client が tab 名
        # `ws-<name>` へ前置するので、ws- 3文字 + 名前が termws の [a-z0-9_-]{1,24} に収まるよう {1,21} に制限。
        path = os.path.join(os.getcwd(), "workspaces.json")   # cwd = .ivy(view 群と同じ置き場)
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except Exception:
            return self._json(200, {"workspaces": []})        # ファイル無し/JSON 不正 → 既定 main へ
        if not isinstance(data, list):
            return self._json(200, {"workspaces": []})
        out, seen = [], set()
        for item in data:
            if not isinstance(item, dict):
                continue
            name = str(item.get("name", "")).strip()
            if not re.fullmatch(r"[a-z0-9_-]{1,21}", name) or name in seen:
                continue
            cwd = item.get("cwd")
            if not cwd:
                continue
            real = os.path.realpath(os.path.expanduser(str(cwd)))
            if not (under_home(real) and os.path.isdir(real)):
                continue
            seen.add(name)
            entry = {"name": name, "cwd": real}
            title = item.get("title")
            if title:
                entry["title"] = str(title)
            out.append(entry)
        return self._json(200, {"workspaces": out})

    def _api_termws(self, qs):
        # WebSocket で in-page xterm.js に PTY を配る。接続スレッドがここに常駐する。
        # 分岐: ade-* = ADE 所有 tmux(従来 _pty_pump)/ それ以外(main/ws-*)= de-tmux(_term_pump)。
        name = qs.get("name", ["main"])[0]
        if not re.fullmatch(r"[a-z0-9_-]{1,24}", name):
            return self._json(400, {"error": "端末名は [a-z0-9_-]{1,24}"})
        cwd = qs.get("cwd", [None])[0]
        if cwd:
            cwd = os.path.realpath(os.path.expanduser(cwd))
            if not (under_home(cwd) and os.path.isdir(cwd)):
                return self._json(400, {"error": "cwd が HOME 配下の実在ディレクトリでない"})
        spawn_claude = qs.get("claude", ["0"])[0] in ("1", "true")   # workspace 端末の初回1回 claude spawn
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
        if _is_ade_term(name):
            _, err = self._ensure_term(name, cwd=cwd, spawn_claude=spawn_claude)   # ADE = tmux session
        else:
            err = self._ensure_term_tm(name, cwd=cwd, spawn_claude=spawn_claude)   # de-tmux = PTY registry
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
        if _is_ade_term(name):
            self._pty_pump(name)                        # tmux attach
        else:
            self._term_pump(name)                       # de-tmux wire protocol

    def _ensure_term_tm(self, name, cwd=None, spawn_claude=False):
        """de-tmux 端末(main / ws-*)を TerminalManager で冪等に確保する。err(tuple)か None を返す。
        新規作成時だけ claude を1回投入する(Phase 0/2 の常設)── 対話 login shell を PTY 子として起こし、
        claude コマンドを打鍵として流す(tmux send-keys の翻訳・claude 終了で shell に戻る・full env)。
        IVY_TERM_NAME を子 env に渡すので glow hook は端末名を知る(Phase 3・tmux 非依存)。"""
        prev = TERM_MANAGER.get(name)
        fresh = prev is None or not prev.live()
        shell = os.environ.get("SHELL") or "/bin/zsh"
        env = {"IVY_TERM_NAME": name}
        try:
            TERM_MANAGER.create(name, [shell, "-il"], env=env, cwd=cwd, on_exit=_term_on_exit)
        except Exception as e:
            return (502, f"端末を作れない: {e}")
        if fresh and (name == "main" or spawn_claude):
            if os.path.isfile(TERM_HOOK_SETTINGS):
                cmd = "claude --settings %s\n" % shlex.quote(TERM_HOOK_SETTINGS)
            else:
                cmd = "claude\n"
            # login shell の ZLE 初期化を待ってから打鍵する(tmux が ready な shell に send-keys するのの翻訳)。
            # 即書きは初期化前の canonical buffer に落ちて取りこぼす恐れ ── 遅延を別スレッドに逃がし handshake は止めない。
            threading.Timer(0.35, lambda: TERM_MANAGER.input(name, cmd.encode())).start()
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

    def _pty_pump(self, name):
        # tmux attach を PTY 内で起動し、PTY<->WS を双方向ポンプする。真実 tmux session は attach が
        # 切れても生きる(host-owned)── だから detach/切断で session は殺さない。
        master, slave = pty.openpty()
        try:
            proc = subprocess.Popen(
                [TMUX, "attach", "-t", f"=ivy-{name}"],
                stdin=slave, stdout=slave, stderr=slave, close_fds=True,
                preexec_fn=lambda: (os.setsid(), fcntl.ioctl(0, termios.TIOCSCTTY, 0)),
                cwd=ROOT)
        except Exception:
            os.close(master); os.close(slave)
            return
        os.close(slave)
        lock = threading.Lock()
        alive = [True]
        def send(payload, opcode=0x2):
            if not alive[0]:
                return
            with lock:
                try:
                    self.wfile.write(ws_frame(payload, opcode)); self.wfile.flush()
                except Exception:
                    alive[0] = False
        def pty_to_ws():
            while alive[0]:
                try:
                    r, _, _ = select.select([master], [], [], 1.0)
                    if master in r:
                        data = os.read(master, 65536)
                        if not data:
                            break
                        send(data, 0x2)
                except OSError:
                    break
            alive[0] = False
            send(b"", 0x8)                              # close フレーム
        reader = threading.Thread(target=pty_to_ws, daemon=True)
        reader.start()
        try:
            while alive[0]:
                fr = ws_read_frame(self.rfile)
                if fr is None:
                    break
                opcode, data = fr
                if opcode == 0x8:                       # close
                    break
                elif opcode == 0x9:                     # ping → pong
                    send(data, 0xA)
                elif opcode == 0x1:                     # text = 制御 JSON(resize)
                    try:
                        m = json.loads(data.decode("utf-8"))
                        if m.get("t") == "r":
                            cols, rows = int(m["c"]), int(m["r"])
                            fcntl.ioctl(master, termios.TIOCSWINSZ,
                                        struct.pack("HHHH", rows, cols, 0, 0))
                    except Exception:
                        pass
                elif opcode == 0x2:                     # binary = キーストローク
                    try:
                        os.write(master, data)
                    except OSError:
                        break
        finally:
            alive[0] = False
            try:
                proc.terminate()                        # attach client だけ落とす ── tmux session は生存
            except Exception:
                pass
            try:
                os.close(master)
            except Exception:
                pass

    # ── ADE(Agent Development Environment)の口 ── 2026-07-08 夜間 yolo v2。
    # 状態検出3層: 公式 claude agents --json(主柱)→ pane_title 分類(orca 移植)→ 静穏フォールバック。
    # tmux target は常に f"=ivy-{name}:"(exact+コロン ── prefix 誤爆と silent-fail を封じる・実測 2026-07-08)。

    def _api_agents(self):
        panes = tmux_panes()
        official = claude_agents_json()
        reg = term_registry()
        now = int(time.time())
        agents = []
        for p in panes:
            st = classify_title(p["title"])                     # 第1層: タイトル分類(orca 移植・最も具体的な証拠)
            if st is None and p["cmd"].lower() in _SHELLS:
                st = "shell"                                    # 前面プロセスが shell = agent 不在(公式 API は見ない ──
                                                                # 別の場所で走る同 cwd の claude session を移してしまう偽陽性)
            if st is None:
                off = official.get(os.path.realpath(p["cwd"]))  # 第2層: pane で何かが走っている時だけ公式 API と突き合わせ
                if off:
                    st = {"busy": "working", "idle": "idle"}.get(off["status"], off["status"])
            if st is None:
                st = "idle" if now - p["activity"] >= 3 else "working"   # 第3層: 3秒静穏
            agents.append({"name": p["name"], "cwd": p["cwd"], "cmd": p["cmd"], "status": st,
                           "title": p["title"][:120], "activity": p["activity"],
                           "url": (f"http://127.0.0.1:{reg[p['name']]}/" if p["name"] in reg else None)})
        return self._json(200, {"agents": agents})

    def _read_body(self, length):
        try:
            return json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception:
            return None

    def _spawn_agent(self, name, cwd, prompt, mode, worktree):
        """spawn の核(単体 spawn と fan-out で共用)。({"name","cwd","url"}, err) を返す。"""
        if not re.fullmatch(r"[a-z0-9_-]{1,20}", name):
            return None, (400, "agent 名は [a-z0-9_-]{1,20}")
        if not (under_home(cwd) and os.path.isdir(cwd)):
            return None, (400, "cwd が HOME 配下の実在ディレクトリでない")
        if mode not in ("default", "acceptEdits", "plan", "bypassPermissions"):
            return None, (400, "permission_mode が不正")
        if worktree:
            cwd, err = make_worktree(cwd, name)
            if err:
                return None, (500, err)
        # 初めての dir では Claude Code の trust ダイアログが出る ── 消さない(設定書き換えでの事前承認は
        # permission classifier が拒否・その判断を尊重)。ダイアログは「入力待ち」として一覧に見え、
        # 端末タブか steer 欄から人が答える。それが ADE として正しい姿。
        url, err = self._ensure_term(name, cwd=cwd)
        if err:
            return None, err
        # 隔離検証(bugs/2026-07-08_worktree-isolation-lost-resurrected-session.md)──
        # `new-session -Ad` は既存 session に付くだけで -c を無視する。kill 後に端末タブ等が
        # cwd 無しで session を復活させていると、agent が worktree でなく元 repo で走る。
        # pane の実 cwd を検証し、ずれていたら作り直して一度だけ再検証する。
        for attempt in (1, 2):
            r = subprocess.run([TMUX, "display-message", "-t", f"=ivy-{name}:", "-p", "#{pane_current_path}"],
                               capture_output=True, text=True, timeout=5)
            actual = (r.stdout or "").strip()
            if actual and os.path.realpath(actual) == os.path.realpath(str(cwd)):
                break
            if attempt == 2:
                return None, (500, f"session の cwd が指定と違う({actual} != {cwd})── 隔離できないので中止")
            subprocess.run([TMUX, "kill-session", "-t", f"=ivy-{name}"], capture_output=True, timeout=5)
            url, err = self._ensure_term(name, cwd=cwd)
            if err:
                return None, err
        cmdline = "claude" + (f" --permission-mode {mode}" if mode != "default" else "")
        if prompt:
            import shlex
            cmdline += " " + shlex.quote(prompt)
        target = f"=ivy-{name}:"
        try:
            subprocess.run([TMUX, "send-keys", "-t", target, "-l", cmdline], capture_output=True, timeout=5, check=True)
            subprocess.run([TMUX, "send-keys", "-t", target, "Enter"], capture_output=True, timeout=5, check=True)
        except Exception:
            return None, (502, "起動コマンドを送れない(session は作成済み)")
        return {"name": name, "cwd": cwd, "url": url}, None

    def _api_agentspawn(self, length):
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        info, err = self._spawn_agent(
            str(req.get("name", "")).strip(),
            os.path.realpath(os.path.expanduser(str(req.get("cwd", "")).strip() or ROOT)),
            str(req.get("prompt", "")).strip(),
            str(req.get("permission_mode", "default")).strip(),
            bool(req.get("worktree")))
        if err:
            return self._json(err[0], {"error": err[1]})
        return self._json(200, info)

    def _api_orchestrate(self, length):
        # orca 核: 1つのプロンプトを N 体に fan-out(各自 worktree 隔離)→ 比較 → 勝者 merge(v3 P0)。
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        prefix = str(req.get("name", "")).strip()
        prompt = str(req.get("prompt", "")).strip()
        mode = str(req.get("permission_mode", "default")).strip()
        cwd = os.path.realpath(os.path.expanduser(str(req.get("cwd", "")).strip() or ROOT))
        try:
            count = max(2, min(5, int(req.get("count", 2))))
        except Exception:
            return self._json(400, {"error": "count が不正"})
        if not re.fullmatch(r"[a-z0-9_-]{1,16}", prefix):
            return self._json(400, {"error": "束の名前は [a-z0-9_-]{1,16}"})
        if not prompt:
            return self._json(400, {"error": "fan-out にはプロンプトが必要"})
        spawned, errors = [], []
        for i in range(1, count + 1):
            info, err = self._spawn_agent(f"{prefix}{i}", cwd, prompt, mode, worktree=True)
            if err:
                errors.append(f"{prefix}{i}: {err[1]}")
            else:
                spawned.append(info)
        if not spawned:
            return self._json(500, {"error": " / ".join(errors) or "全滅"})
        return self._json(200, {"agents": spawned, "errors": errors, "prefix": prefix})

    def _agent_repo_of(self, name):
        """agent の worktree パスと親 repo ルートを引く。(wt, repo, branch, err)
        pane が死んでいても ~/ivy-worktrees/*/<name> から辿る ── kill 後に cleanup できない
        痛みの是正(worktree 自走テストで発見 2026-07-08)。"""
        pane = next((p for p in tmux_panes() if p["name"] == name), None)
        if pane is not None:
            wt = pane["cwd"]
        else:
            hits = [p for p in glob.glob(os.path.join(HOME, "ivy-worktrees", "*", name))
                    if os.path.isdir(p)]
            if len(hits) != 1:
                return None, None, None, ("agent が見つからない" if not hits else "同名 worktree が複数あって特定できない")
            wt = hits[0]
        def git(*args, cwd=wt):
            return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=30)
        if git("rev-parse", "--is-inside-work-tree").returncode != 0:
            return None, None, None, "agent の cwd が git repo でない"
        common = git("rev-parse", "--git-common-dir").stdout.strip()
        if not os.path.isabs(common):
            common = os.path.realpath(os.path.join(wt, common))
        repo = os.path.dirname(common)              # <repo>/.git → <repo>
        branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        return wt, repo, branch, None

    def _api_agentmerge(self, length):
        # 勝者 merge: base repo に squash で stage して止める(commit は人間 ── orca の
        # 「commit を暗黙に作らない/失わない」原則の翻訳)。
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        name = str(req.get("name", ""))
        wt, repo, branch, err = self._agent_repo_of(name)
        if err or not wt or not repo or not branch:
            return self._json(404, {"error": err or "agent の repo 情報が引けない"})
        if os.path.realpath(wt) == os.path.realpath(repo):
            return self._json(400, {"error": "この agent は worktree 隔離でない(merge 対象がない)"})
        # agent は書きっぱなしで commit しないことが多い ── merge 前に agent の branch 上で自動 commit
        # (base への commit は変わらず人間。agent 自身の branch に固めるだけ・e2e 実測 2026-07-08 の穴の修正)。
        dirty = subprocess.run(["git", "-C", wt, "status", "--porcelain", "--untracked-files=all"],
                               capture_output=True, text=True, timeout=30).stdout.strip()
        if dirty:
            subprocess.run(["git", "-C", wt, "add", "-A"], capture_output=True, timeout=30)
            subprocess.run(["git", "-C", wt, "-c", "user.email=ivy@local", "-c", "user.name=ivy-agent",
                            "commit", "-m", f"ivy: agent {name} の作業を merge 前に固める"],
                           capture_output=True, timeout=30)
        r = subprocess.run(["git", "-C", repo, "merge", "--squash", branch],
                           capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return self._json(409, {"error": "merge --squash が失敗(衝突か)", "detail": (r.stderr or r.stdout)[-400:]})
        staged = subprocess.run(["git", "-C", repo, "diff", "--cached", "--numstat"],
                                capture_output=True, text=True, timeout=30).stdout
        return self._json(200, {"ok": True, "repo": repo, "branch": branch,
                                "staged_files": len(staged.splitlines()),
                                "note": "staged で止めた ── commit はあなたが行う"})

    def _api_agentcleanup(self, length):
        # 敗者の掃除: preflight(dirty 拒否・orca の delete-preflight 原則)→ session/ttyd kill →
        # worktree remove。branch は残す(commit を暗黙に失わない・掃除は明示の別作業)。
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        name, force = str(req.get("name", "")), bool(req.get("force"))
        wt, repo, branch, err = self._agent_repo_of(name)
        if err or not wt or not repo:
            return self._json(404, {"error": err or "agent の repo 情報が引けない"})
        if os.path.realpath(wt) == os.path.realpath(repo):
            return self._json(400, {"error": "worktree 隔離でない agent は cleanup 対象外(kill を使う)"})
        dirty = subprocess.run(["git", "-C", wt, "status", "--porcelain", "--untracked-files=all"],
                               capture_output=True, text=True, timeout=30).stdout.strip()
        if dirty and not force:
            return self._json(409, {"error": "worktree に未コミットの変更がある(force で消せるが戻らない)",
                                    "dirty_lines": len(dirty.splitlines())})
        subprocess.run([TMUX, "kill-session", "-t", f"=ivy-{name}"], capture_output=True, timeout=5)
        subprocess.run(["pkill", "-f", f"ttyd.*ivy-{name}"], capture_output=True, timeout=5)
        reap_under_cwd(wt)                           # worktree 内で worker が立てた serve 等を対で落とす
        args = ["git", "-C", repo, "worktree", "remove"] + (["--force"] if force else []) + [wt]
        r = subprocess.run(args, capture_output=True, text=True, timeout=60)
        if r.returncode != 0:
            return self._json(500, {"error": "worktree remove 失敗", "detail": (r.stderr or "")[-300:]})
        return self._json(200, {"ok": True, "removed": wt, "branch_kept": branch})

    def _api_agentsend(self, length):
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        name, text = str(req.get("name", "")), str(req.get("text", ""))
        keys = str(req.get("keys", ""))
        if not re.fullmatch(r"[a-z0-9_-]{1,20}", name) or not (text.strip() or keys):
            return self._json(400, {"error": "name か text が不正"})
        target = f"=ivy-{name}:"
        if keys:                                 # 生キー1つ ── 許可待ち/trust に面から答える(whitelist 固定)
            if keys not in ("Enter", "Escape", "Up", "Down", "Tab", "1", "2", "3", "y", "n"):
                return self._json(400, {"error": "keys が whitelist 外"})
            try:
                subprocess.run([TMUX, "send-keys", "-t", target, keys], capture_output=True, timeout=5, check=True)
            except Exception:
                return self._json(404, {"error": "送れない(session が無いか死んでいる)"})
            return self._json(200, {"ok": True})
        try:
            if "\n" in text:                     # 複数行は bracketed paste(1つの入力として貼る・実測 2026-07-08)
                subprocess.run([TMUX, "load-buffer", "-b", "ivybuf", "-"], input=text, text=True, capture_output=True, timeout=5, check=True)
                subprocess.run([TMUX, "paste-buffer", "-p", "-b", "ivybuf", "-t", target], capture_output=True, timeout=5, check=True)
            else:                                # -l = テキストとして送る(Enter 等のキー名誤爆を封じる)
                subprocess.run([TMUX, "send-keys", "-t", target, "-l", text], capture_output=True, timeout=5, check=True)
            subprocess.run([TMUX, "send-keys", "-t", target, "Enter"], capture_output=True, timeout=5, check=True)
        except Exception:
            return self._json(404, {"error": "送れない(session が無いか死んでいる)"})
        return self._json(200, {"ok": True})

    def _api_agentkill(self, length):
        req = self._read_body(length)
        if req is None:
            return self._json(400, {"error": "bad request body"})
        name, mode = str(req.get("name", "")), str(req.get("mode", "interrupt"))
        if not re.fullmatch(r"[a-z0-9_-]{1,20}", name):
            return self._json(400, {"error": "name が不正"})
        target = f"=ivy-{name}:"
        try:
            if mode == "interrupt":
                subprocess.run([TMUX, "send-keys", "-t", target, "C-c"], capture_output=True, timeout=5, check=True)
            elif mode == "kill":
                subprocess.run([TMUX, "kill-session", "-t", f"=ivy-{name}"], capture_output=True, timeout=5, check=True)
                subprocess.run(["pkill", "-f", f"ttyd.*ivy-{name}"], capture_output=True, timeout=5)
            else:
                return self._json(400, {"error": "mode は interrupt か kill"})
        except Exception:
            return self._json(404, {"error": "対象 session が無い"})
        return self._json(200, {"ok": True})

    def _api_agentdiff(self, qs):
        name = qs.get("name", [""])[0]
        pane = next((p for p in tmux_panes() if p["name"] == name), None)
        if pane is None:
            return self._json(404, {"error": "agent が見つからない"})
        cwd = pane["cwd"]
        def git(*args, timeout=15):
            return subprocess.run(["git", "-C", cwd] + list(args), capture_output=True, text=True, timeout=timeout)
        if git("rev-parse", "--is-inside-work-tree").returncode != 0:
            return self._json(200, {"cwd": cwd, "git": False})
        branch = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        base = git("config", f"branch.{branch}.base").stdout.strip()
        if not base:                             # base 未設定なら HEAD 比較(作業ツリーの変化だけ見せる)
            base = "HEAD"
        mb = git("merge-base", base, "HEAD").stdout.strip() if base != "HEAD" else "HEAD"
        stat = git("diff", "--numstat", "-M", mb).stdout
        files = []
        for line in stat.splitlines():
            f = line.split("\t")
            if len(f) == 3:
                files.append({"add": f[0], "del": f[1], "path": f[2]})
        untracked = [l[3:] for l in git("status", "--porcelain", "--untracked-files=all").stdout.splitlines()
                     if l.startswith("?? ")]
        patch = git("diff", mb).stdout
        if len(patch) > 200_000:
            patch = patch[:200_000] + "\n…(200KB で打ち切り)"
        return self._json(200, {"cwd": cwd, "git": True, "branch": branch, "base": base,
                                "files": files, "untracked": untracked, "patch": patch})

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

    def _ade_call(self, rest, payload=None):
        """daemon への内部呼び出し(プロキシと違い応答を dict で返す)。失敗は None。"""
        if not self._ensure_ade_daemon():
            return None
        url = f"http://127.0.0.1:{ADE_PORT}/{rest}"
        headers = {"Content-Type": "application/json"}
        body = None
        if payload is not None:
            body = json.dumps(payload).encode("utf-8")
            token = self._ade_token()
            if token:
                headers["X-ADE-Token"] = token
        try:
            req = urllib.request.Request(url, data=body, headers=headers,
                                         method="POST" if body is not None else "GET")
            with urllib.request.urlopen(req, timeout=10) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            return None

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
        if path.startswith("/api/ade/"):
            body = self.rfile.read(length) if length else b"{}"
            return self._ade_proxy(path[len("/api/ade/"):], body=body)
        if path == "/save":
            return self._save(length)
        if path == "/api/chatappend":
            return self._chatappend(length)
        if path == "/api/chatclear":
            return self._chatclear(length)
        if path == "/api/open":
            return self._api_open(length)
        if path == "/api/agentspawn":
            return self._api_agentspawn(length)
        if path == "/api/agentsend":
            return self._api_agentsend(length)
        if path == "/api/agentkill":
            return self._api_agentkill(length)
        if path == "/api/orchestrate":
            return self._api_orchestrate(length)
        if path == "/api/agentmerge":
            return self._api_agentmerge(length)
        if path == "/api/agentcleanup":
            return self._api_agentcleanup(length)
        if path == "/api/layoutreport":
            return self._api_layoutreport(length)
        if path == "/api/upload":
            return self._api_upload(length)
        if path == "/api/import":
            return self._api_import(length)
        if path == "/api/savefile":
            return self._api_savefile(length)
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
    # single-instance(自己健全化・orca gap 実装 2026-07-14): 既に :PORT が居れば静かに譲る。
    # serve.sh も LISTEN を見るが、python を直起動した時に traceback でなく1行で落ちるための保険。
    try:
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError as e:
        if getattr(e, "errno", None) in (48, 98):   # EADDRINUSE (macOS 48 / Linux 98)
            print(f":{PORT} は使用中 ── 既存 ivy-serve に譲って exit")
            sys.exit(0)
        raise
    # de-tmux 移行: 旧経路が残した人間端末の tmux(ivy-main / ivy-ws-*)を掃除する ── de-tmux 後は
    # main/ws-* を TerminalManager が持つので、古い tmux session が生き続けると claude が二重に走る。
    # ADE(ivy-ade-*)は daemon 所有なので触らない。
    try:
        for r in tmux_panes():
            nm = r["name"]
            if nm == "main" or nm.startswith("ws-"):
                subprocess.run([TMUX, "kill-session", "-t", f"=ivy-{nm}"],
                               capture_output=True, timeout=5)
    except Exception:
        pass
    atexit.register(TERM_MANAGER.shutdown)               # 二段 shutdown(SIGHUP→SIGTERM→SIGKILL)
    with httpd:
        print(f"ivy workbench serve at http://localhost:{PORT}/  root={ROOT}")
        httpd.serve_forever()
