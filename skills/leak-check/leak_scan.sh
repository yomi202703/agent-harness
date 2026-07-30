#!/bin/sh
# leak_scan.sh ── commit に PII/secret/実データを巻き込まないかの事前ゲート(rika-chan の commit 前に挟む)。
# usage:
#   sh leak_scan.sh                # 既定: staged 集合(git diff --cached)。無ければ tracked 全体。
#   sh leak_scan.sh --tracked      # 追跡ファイル全体を監査
#   sh leak_scan.sh --staged       # staged のみ(commit 直前ゲート・pre-commit hook 向け)
#   sh leak_scan.sh <file>...       # 明示ファイル群
#   sh leak_scan.sh --records-from <f>  # pre-push hook 用: mode/oid 付きレコード(push される blob を読む)
#   sh leak_scan.sh --files-from <f>    # 旧 hook 互換: path 一覧(中身は作業ツリー)
#
# 検出(高信号・保守側=疑わしきは warn/fail に倒す):
#   [SECRET]   API key/token・sk-/ghp_/AKIA・PEM 秘密鍵・api_key= 形       → fail(exit 1)
#   [EMAIL]    個人 email(noreply/example/invalid は除外)                → fail
#   [HOMEPATH] 絶対ホームパス /Users/<名> ・/home/<名> ・C:\Users\<名>      → fail(placeholder 名は除外)
#   [DATAFILE] 追跡下の binary データ(xlsx/pdf/docx/csv 等)               → warn(実/顧客データでないか確認)
#   [DENY]     ローカル denylist(実名・勤務先・顧客名 等)の語             → fail
#
# denylist: 2スコープを合成する(どちらも1行1語・# コメント可・gitignore 必須=それ自体が PII)。
#   global = このディレクトリの .leak-denylist       ── マシン上の全 repo に効く
#   repo   = <repo root>/.leak-denylist              ── その repo だけに効く
#   実名・勤務先・顧客名など「generic パターンでは拾えない自分固有の語」をここに置くと fail 検出できる。
#   語は既定で平文部分一致。`re:<正規表現>` と書くとその repo 固有の形(申込番号13桁 等)を pattern で張れる。
#   repo 側 denylist が tracked だと GATE: error(それ自体が PII の平文台帳なので追跡してはならない)。
# denyexempt: <repo root>/.leak-denyexempt(1行1語・# コメント可・gitignore 必須=それ自体が PII)。
#   global の語を「この repo だけ」外す。顧客名を global に置くと全 repo を予防的に守れるが、
#   その顧客の仕事そのものを持つ repo では台帳の見出し行にまで正当に載るので commit が構造的に
#   不可能になる(MSprimary で実測・2026-07-30)。語を global から抜くと全 repo で守りが消え、
#   必要な repo 全部に repo denylist を配ると平文の PII が repo の数だけ増える。だから既定は
#   守りのままにして、例外を「その例外が実在する repo の側」で1語ずつ宣言する形にした。
#   外せるのは global スコープの語だけ ── repo 側 denylist はその repo のために足した語なので、
#   同じ repo が自分で無効化するのは宣言として意味を成さない。
#   `re:` 行は受けない(広い pattern 一発で検出器が丸ごと死ぬため。外すのは逐語の1語ずつ)。
#   抑制は必ず数で見える([DENY-EXEMPT])。当たらなかった宣言は stale として報告する。
# allowhome: <repo root>/.leak-allowhome(1行1ホーム・# コメント可・追跡してよい)。
#   他機を設計する文書は、その機械のホーム(provisioning 先の /home/agent 等)を書かざるを得ない。
#   行内 `leak-ok` はそこでは使えない ── shell block と、実行者がそのまま写す JSON の中に抑制印が
#   混ざり、文書のほうが壊れる。だから宣言を repo 側に置く。安全性は3つで担保する:
#     1. 項目は「ホーム根 + 名前1つ」に限る(/home のような根だけの宣言は検出器を丸ごと無効化する)。
#     2. 走査している機械自身のホームは決して宣言できない ── 自分の家だけは許可できない。
#     3. 抑制は必ず数で見える([ALLOWHOME])。何も抑制していない宣言は stale として報告する。
#   EMAIL のホスト許可リストを退けた判断とは別物である。あちらは「誰も思いつかなかったホストの分だけ
#   静かに狭くなる」グローバルな網の穴だった。こちらは repo が自分の設計対象を1つずつ名指しする。
# 出力: カテゴリ別 file:line の fingerprint(len/head/伏せ字)のみ ── マッチした生の値は印字しない
#   (scan 出力は scrollback/transcript に落ちるため、印字自体が再漏洩になる)。処置は file:line から開く。
#   exit 1 = 巻き込み危険あり。
# [SCAN-SET](毎回): 列挙件数・本文を実際に走査した件数・未走査の件数を理由別の内訳で印字し、
#   中身を1バイトも読めなかった path は名指しする。「走査集合が黙って縮んだ」を pass と読み違えない
#   ための計器 ── 検出器が 0 件なのと検査対象が 0 件なのは、件数を出さない限り同じ pass に見える。
#   スキップは全経路が計上される(暗黙の continue を作らない)。列挙があるのに本文を1件も読めず、
#   内容取得不能が1件以上あれば GATE: error(exit 2)── 全盲の走行を pass として通さない
#   (方針上のスキップ = binary・submodule だけで 0 件になった時は warn)。
# 読む中身: commit/push される「その blob」を読む(作業ツリーではなく)。
#   --staged / --auto(staged) = index の blob・--records-from = push される commit の blob。
#   作業ツリーだけを見る gate は、commit 後に手元で消した secret を pass と報告する(監査 F3/D4)。
#   --tracked は作業ツリーを読み、disk に無い時だけ object へ落ちる(sparse checkout)。明示ファイル群と
#   --files-from は oid を持たないので作業ツリーだけ ── 読めなければ未走査として計上・名指しする。
# [STALE-SUPPRESSION](情報のみ・fail にしない): `leak-ok` 行を suppress 無効で再検査し、どの検出器にも
#   当たらない行を候補として報告する。引用符/backtick 内の `leak-ok`(定義・doc の言及)は対象外。
#
# 反肥大 gate: 判定は決定論の平文パターンのみ。汎用 PII の網羅は狙わず「実際に漏れた種別」を確実に殺す。

set -u
here="$(cd "$(dirname "$0")" && pwd)"
mode="${1:---auto}"

# 走査対象一覧は temp file 経由で python へ渡す(heredoc が stdin を占有するため pipe は使えない)。
# 中身は NUL 区切りの git 構造レコード ── path に改行/タブが入ってもレコードが割れない。
flist="$(mktemp)"
trap 'rm -f "$flist"' EXIT HUP INT TERM

# --- 走査対象の決定 ---
# 列挙は必ず core.quotePath=false と -z の両方で受ける。
#   quotePath は git の既定が true で、非 ASCII を含む path を "\346\227\245..." と octal escape した
#   別文字列で返す。その文字列は disk に存在しないので対象が黙って走査集合から落ち、検査していない
#   のに GATE: pass と出る(実測で 842 中 664 件 = 79% が escape される repo があった)。
#   quotePath=false だけでは足りない ── tab は git 2.50 でも C-quote されるので -z が要る。
#   repo/machine の git config に依存させて直すのは不可: 設定の無い machine で計器が無言で死ぬ、
#   というのが元の欠陥そのもの。
# path だけでなく mode と blob oid も一緒に受ける。
#   mode = gitlink(160000)を「親からは中身が見えない submodule」として名指しするため
#   oid  = 作業ツリーではなく commit/push される中身そのものを読むため
# fmt: records = git の構造出力(ls-files -s / ls-tree / diff --raw) / names = 素の path 列
# src: object = blob を読む(commit/push される中身) / worktree = disk を読む
gitq() { git -c core.quotePath=false "$@" 2>/dev/null; }
fmt=records
src=worktree

# 列挙コマンドの exit status は必ず捕まえる。失敗した git も読めなかった file も空を返すので、
# status を見ないと「列挙が壊れた」と「対象が本当に 0 件」が同じ空集合に潰れ、無検査の pass になる。
enum_err=""

case "$mode" in
  --tracked)
    gitq ls-files -s -z > "$flist" || enum_err="git ls-files -s (--tracked)" ;;
  --staged)
    # commit されるのは作業ツリーではなく index の中身なので index blob を読む。
    # R/T も拾う ── ACM だけだと rename だけの commit が空集合になり、無検査の pass になる。
    src=object
    gitq diff --cached --raw -z --diff-filter=ACMRT > "$flist" || enum_err="git diff --cached (--staged)" ;;
  --records-from)
    # pre-push hook 用: mode/oid 付きレコードを受け、push される blob を読む
    src=object
    cat "${2:-/dev/null}" > "$flist" 2>/dev/null || enum_err="レコード file を読めない (--records-from ${2:-/dev/null})" ;;
  --files-from)
    # 旧 hook 互換: path 一覧(NUL 区切りでも改行区切りでも読む)。中身は作業ツリーから。
    fmt=names
    cat "${2:-/dev/null}" > "$flist" 2>/dev/null || enum_err="path 一覧を読めない (--files-from ${2:-/dev/null})" ;;
  --auto)
    # staged が空なのは正常(そのまま tracked 全体へ落ちる)。空でも status が非 0 なら故障。
    src=object
    gitq diff --cached --raw -z --diff-filter=ACMRT > "$flist" || enum_err="git diff --cached (--auto)"
    if [ -z "$enum_err" ] && [ ! -s "$flist" ]; then
      src=worktree
      gitq ls-files -s -z > "$flist" || enum_err="git ls-files -s (--auto)"
    fi ;;
  *)
    fmt=names
    printf '%s\0' "$@" > "$flist" ;;   # 明示ファイル群(改行区切りだと path 中の改行で割れる)
esac

# 列挙の失敗を「走査対象なし」と読ませない ── 計器が動かなかった走行は pass でも 0 件でもない。
if [ -n "$enum_err" ]; then
  echo "GATE: error (走査対象の列挙に失敗 ── $enum_err)"
  echo "  空の列挙を「対象なし」と読むと検査せずに pass になる。repo 外での実行か git の故障を疑う"
  exit 2
fi

if [ ! -s "$flist" ]; then
  echo "[SCAN-SET] 列挙 0 件 / 本文走査 0 ── 走査対象なし"
  echo "GATE: pass (走査対象ファイルなし)"; exit 0
fi

deny="$here/.leak-denylist"

# repo スコープの宣言の在り処。gitignore される2種(denylist・denyexempt)は git common dir を
# 正とする。2026-07-30 実測: linked worktree では作業ツリー根の宣言が存在しないので DENY 検出器が
# 黙って狭まり(語 2 件 → 1 件)、語入りの blob が pass で着地した。common dir は通常の worktree でも
# --separate-git-dir でも両 worktree から同一の値を返した唯一のアンカーで、作業ツリーの外なので
# tracked になり得ない。`dirname(--git-common-dir)` と `git worktree list` の先頭 entry はどちらも
# separate-git-dir で本体 worktree を指さなかったので採らない。
# .leak-allowhome は移さない ── あれは「この repo は他機のホームを書く」という公開可能な宣言で
# 意図的に tracked、つまり linked worktree にも checkout で付いてくる(実測)。
gitcommon="$(git rev-parse --git-common-dir 2>/dev/null)"
[ -n "$gitcommon" ] && gitcommon="$(cd "$gitcommon" 2>/dev/null && pwd)"
gitdir="$(git rev-parse --git-dir 2>/dev/null)"
[ -n "$gitdir" ] && gitdir="$(cd "$gitdir" 2>/dev/null && pwd)"
linked_wt=0
[ -n "$gitdir" ] && [ -n "$gitcommon" ] && [ "$gitdir" != "$gitcommon" ] && linked_wt=1

deny_common=""
[ -n "$gitcommon" ] && [ -f "$gitcommon/leak-denylist" ] && deny_common="$gitcommon/leak-denylist"
exempt_common=""
[ -n "$gitcommon" ] && [ -f "$gitcommon/leak-denyexempt" ] && exempt_common="$gitcommon/leak-denyexempt"

# 旧位置 <repo root>/.leak-* も読み続ける(移行)。追跡されていたら error で止める
# (denylist は語そのものが PII の平文列挙なので、tracked = 漏洩そのもの)。
deny_repo=""
top="$(git rev-parse --show-toplevel 2>/dev/null)"
if [ -n "$top" ] && [ -f "$top/.leak-denylist" ]; then
  deny_repo="$top/.leak-denylist"
  if git -C "$top" ls-files --error-unmatch ".leak-denylist" >/dev/null 2>&1; then
    echo "GATE: error (repo denylist が tracked ── .leak-denylist は語そのものが PII)"
    echo "  git rm --cached .leak-denylist && echo .leak-denylist >> .gitignore"
    exit 2
  fi
fi

# repo スコープの denyexempt ── <repo root>/.leak-denyexempt。global の語をこの repo だけ外す。
# denylist と同じく語そのものが PII なので、追跡されていたら error で止める。
deny_exempt=""
if [ -n "$top" ] && [ -f "$top/.leak-denyexempt" ]; then
  deny_exempt="$top/.leak-denyexempt"
  if git -C "$top" ls-files --error-unmatch ".leak-denyexempt" >/dev/null 2>&1; then
    echo "GATE: error (denyexempt が tracked ── .leak-denyexempt は語そのものが PII)"
    echo "  git rm --cached .leak-denyexempt && echo .leak-denyexempt >> .gitignore"
    exit 2
  fi
fi

# repo スコープの allowhome ── <repo root>/.leak-allowhome。denylist と違い追跡してよい
# (語そのものは PII ではなく、むしろ「この repo は他機のホームを書く」という公開可能な宣言)。
allow_repo=""
if [ -n "$top" ] && [ -f "$top/.leak-allowhome" ]; then
  allow_repo="$top/.leak-allowhome"
fi

# python は python3 優先・無ければ python(Windows は python3 が無いことがある ── windows-share A3)
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "GATE: error (python3/python 不在 ── leak_scan を動かせない)"; exit 2; }

"$PY" - "$deny" "$flist" "$deny_repo" "$fmt" "$src" "$allow_repo" "$deny_exempt" \
  "$deny_common" "$exempt_common" "$linked_wt" <<'PY'
import re, sys, os, subprocess, unicodedata

# path は disk 上の実バイトを surrogateescape で保持するので、印字が UnicodeEncodeError で
# 落ちうる。gate が traceback で死ぬより escape して出しきるほうが良い。
try:
    sys.stdout.reconfigure(errors='backslashreplace')
except Exception:
    pass

deny_path = sys.argv[1]
deny_repo_path = sys.argv[3] if len(sys.argv) > 3 else ''
fmt = sys.argv[4] if len(sys.argv) > 4 else 'names'
src_pref = sys.argv[5] if len(sys.argv) > 5 else 'worktree'
allow_repo_path = sys.argv[6] if len(sys.argv) > 6 else ''
deny_exempt_path = sys.argv[7] if len(sys.argv) > 7 else ''
# git common dir 側(全 worktree 共有・正)。旧位置と両方読む ── 移行中の repo を落とさない。
deny_common_path = sys.argv[8] if len(sys.argv) > 8 else ''
exempt_common_path = sys.argv[9] if len(sys.argv) > 9 else ''
linked_worktree = (sys.argv[10] if len(sys.argv) > 10 else '0') == '1'

# --- 走査対象レコードの読み取り ---
# 1レコード = (path, mode, blob oid)。NUL 区切りで受ける(改行/タブを含む path で割れないため)。
# NUL が1つも無いファイルは旧来の改行区切りとみなす(--files-from の後方互換)。
LSFILES = re.compile(rb'^([0-7]{6}) ([0-9a-f]{40,}) [0-3]\t(.*)$', re.S)   # ls-files -s
LSTREE = re.compile(rb'^([0-7]{6}) (?:blob|tree|commit) ([0-9a-f]{40,})\t(.*)$', re.S)
ALLZERO = re.compile(rb'^0+$')

def parse_records(raw, fmt):
    fields = raw.split(b'\0') if b'\0' in raw else raw.split(b'\n')
    recs, i = [], 0
    while i < len(fields):
        fl = fields[i]
        i += 1
        if fmt == 'names':
            fl = fl.rstrip(b'\r')
        if not fl.strip():
            continue
        if fmt == 'names':
            recs.append((fl, None, None))
            continue
        if fl.startswith(b':'):
            # diff --raw -z: ':<srcmode> <dstmode> <srcoid> <dstoid> <status>' の後に path が別 field
            # (rename/copy は src と dst の2つ続く ── 走査したいのは dst 側)
            p = fl[1:].split(b' ')
            if len(p) < 5:
                continue
            npath = 2 if p[4][:1] in (b'R', b'C') else 1
            paths = fields[i:i + npath]
            i += npath
            if paths and paths[-1]:
                recs.append((paths[-1], p[1], p[3]))
            continue
        m = LSFILES.match(fl) or LSTREE.match(fl)
        if m:
            recs.append((m.group(3), m.group(1), m.group(2)))
        else:
            recs.append((fl, None, None))   # 想定外の形は path として扱う(黙って落とさない)
        continue
    return recs

records, _seen = [], set()
for _p, _m, _o in parse_records(open(sys.argv[2], 'rb').read(), fmt):
    # os.fsdecode = disk 上の実バイトを保つ復号(不正 UTF-8 も surrogateescape で往復する)。
    # ここを普通の decode にすると、その path で open できず対象が黙って落ちる。
    f = os.fsdecode(_p)
    oid = None if (_o is None or ALLZERO.match(_o)) else _o.decode('ascii')
    fmode = _m.decode('ascii') if _m else ''
    # object を読む時は同じ path の別 blob(複数 ref の push)を別物として扱う
    key = (f, oid) if src_pref == 'object' else f
    if key in _seen:
        continue
    _seen.add(key)
    records.append((f, fmode, oid))

# binary 判定は先頭 SNIFF_N バイトだけで足りる。全体を読んでから捨てると、追跡下の
# 大きな binary(png/mp4/so 等)を毎回まるごと RAM に載せることになる。
SNIFF_N = 2048
CHUNK = 65536
BINARY = object()   # 「先頭に NUL ── binary としてスキップ」を表す番兵(None = 読めなかった とは別物)

def is_binary_head(head):
    return b'\x00' in head[:SNIFF_N]

# --- blob 読み出し ── git cat-file --batch を1本だけ立てる ---
# 入力は oid のみ。16進なので改行も NUL も含みえず、path で protocol が壊れない。
class Blobs:
    def __init__(self):
        self.p, self.dead = None, False

    def _proc(self):
        if self.p is None and not self.dead:
            try:
                self.p = subprocess.Popen(
                    ['git', 'cat-file', '--batch'],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
            except Exception:
                self.dead = True
        return self.p

    def _kill(self):
        # pipe の同期を失った reader は捨てる。読み進めた位置が分からないまま続けると、
        # 以降の全ファイルが別の object の中身とすり替わって黙って誤判定になる。
        self.dead = True
        p, self.p = self.p, None
        if p is not None:
            try:
                p.stdin.close()
                p.stdout.close()
                p.wait(timeout=5)
            except Exception:
                pass

    def read(self, oid, sniff=False):
        """blob の中身を返す。sniff=True なら先頭に NUL がある時点で BINARY を返す
        (payload は同期のため最後まで読み捨てる)。blob でない object は None。"""
        p = self._proc()
        if p is None:
            return None
        try:
            p.stdin.write((oid + '\n').encode('ascii'))
            p.stdin.flush()
            hdr = p.stdout.readline().split()
            if len(hdr) == 2 and hdr[1] in (b'missing', b'ambiguous'):
                return None      # 本文が続かない形 ── pipe は同期したまま
            if len(hdr) < 3 or not hdr[2].isdigit():
                self._kill()     # 何バイト読み飛ばせばよいか分からない = 当て推量は禁物
                return None
            n = int(hdr[2])
            # blob 以外(commit/tag)でも git は既に <size> バイト + LF を書いている。
            # 読み捨てずに抜けると pipe がずれ、次の read が中身を header として解釈する。
            drop = hdr[1] != b'blob'
            got, out, binary = 0, [], False
            while got < n:
                chunk = p.stdout.read(min(CHUNK, n - got))
                if not chunk:
                    self._kill()
                    return None
                got += len(chunk)
                if drop or binary:
                    continue     # 同期のために読むだけ ── 保持しない
                out.append(chunk)
                if sniff and len(out) == 1 and is_binary_head(chunk):
                    binary, out = True, []
            p.stdout.read(1)     # 末尾 LF
            if drop:
                return None
            return BINARY if binary else b''.join(out)
        except Exception:
            self._kill()
            return None

    def close(self):
        if self.p is not None:
            try:
                self.p.stdin.close()
                self.p.wait(timeout=5)
            except Exception:
                pass

blobs = Blobs()

def read_worktree(f, sniff=False):
    try:
        with open(f, 'rb') as fh:
            head = fh.read(SNIFF_N)
            if sniff and is_binary_head(head):
                return BINARY, None      # 本文は読まない(大きな binary を RAM に載せない)
            if len(head) < SNIFF_N:
                return head, None
            return head + fh.read(), None
    except FileNotFoundError:      # broken symlink もここ
        return None, 'disk に無い'
    except IsADirectoryError:
        return None, 'ディレクトリ'
    except Exception:
        return None, '読取不能'

def get_content(f, oid, prefer, sniff=False):
    """(bytes|BINARY, 出所, 注記) を返す。読めなければ (None, None, 理由)。どの経路も必ず理由を返す。"""
    if prefer == 'object' and oid:
        data = blobs.read(oid, sniff)
        if data is not None:
            return data, 'object', None
        data, why = read_worktree(f, sniff)
        if data is not None:
            return data, 'worktree', 'object-fallback'
        return None, None, f'blob 読取不能 / {why}'
    data, why = read_worktree(f, sniff)
    if data is not None:
        return data, 'worktree', None
    if oid:
        blob = blobs.read(oid, sniff)
        if blob is not None:
            return blob, 'object', f'worktree-fallback:{why}'
    return None, None, why

# denylist(ローカル・個人固有語)。global(skill 直下)と repo(<repo root>/.leak-denylist)を合成する。
# 語の形: 既定は平文部分一致 / `re:<正規表現>` はその repo 固有の形(申込番号 13桁 等)を張るための pattern。
# 各項は (scope, 表示用の長さ, 判定関数) ── 生の語は出力に出さない。
#
# 照合は正規化して畳んだ側で行う。宣言ファイルの綴りは触らない ── 直すのは比較であって
# owner が書いた語ではない。理由は2つとも実測(2026-07-30):
#   NFC で宣言した日本語名が NFD の本文に当たらない。macOS の filesystem は NFD を返し、
#   他ツール由来のテキストは NFC で来るので、同じ名前が両方の形で repo に入る。
#   `Tanaka` と宣言して `tanaka` が通る。部分一致なので case を畳んでも網の形は変わらない。
# `re:` の pattern には IGNORECASE を足さない ── 書いた人の pattern の意味を黙って変える方が
# 危ない。case を畳みたい pattern は書き手が `(?i)` を付ける(SKILL.md に明記)。
def _deny_norm(s):
    return unicodedata.normalize('NFC', s)

def _deny_fold(s):
    return _deny_norm(s).casefold()

deny_terms = []
bad_patterns = []

# denyexempt(repo スコープ)── global の語をこの repo だけ外す。語そのものは出力に出さない。
# 逐語の1語ずつだけを受ける: `re:` を許すと広い pattern 一発で検出器が丸ごと死ぬ。
exempt_terms = {}
bad_exempt = []
for _ep in (exempt_common_path, deny_exempt_path):
  if _ep and os.path.exists(_ep):
    for ln in open(_ep, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        if t.startswith('re:'):
            bad_exempt.append('re: 行は受けない(外すのは逐語の1語ずつ)')
            continue
        # denylist 側の語と突き合わせるので、同じ正規形に寄せる。片方が NFC・片方が NFD だと
        # 宣言した例外が黙って効かず、その repo では正当な語で gate が落ち続ける。
        # 検出と同じ段で畳む。norm だけで持つと、大小だけ違う宣言が membership を外し、
        # 宣言した例外が黙って効かないまま検出器は case を畳んで撃ち続ける ── denyexempt が
        # 解くはずの「commit が構造的に不可能」をそのまま作る(2026-07-30 に実測)。
        exempt_terms[_deny_fold(t)] = 0

def load_denylist(path, scope):
    if not path or not os.path.exists(path):
        return
    for ln in open(path, encoding='utf-8', errors='ignore'):
        t = ln.strip()
        if not t or t.startswith('#'):
            continue
        # 外せるのは global の語だけ。repo 側 denylist はこの repo のために足した語なので、
        # 同じ repo が自分で無効化するのは宣言として意味を成さない。
        if scope == 'global' and _deny_fold(t) in exempt_terms:
            exempt_terms[_deny_fold(t)] += 1
            continue
        if t.startswith('re:'):
            pat = _deny_norm(t[3:].strip())
            if not pat:
                continue
            try:
                rx = re.compile(pat)
            except re.error as e:
                # 壊れた pattern を黙って no-op にしない ── 張ったつもりの網が無いのが最悪
                bad_patterns.append(f'{scope}: re: 行がコンパイルできない ({e})')
                continue
            # pattern は畳まない側の行に当てる(書き手の pattern の意味を変えないため)
            deny_terms.append((scope, len(pat), False, rx.search))
        else:
            needle = _deny_fold(t)
            deny_terms.append((scope, len(t), True, lambda folded, n=needle: n in folded))

load_denylist(deny_path, 'global')
load_denylist(deny_common_path, 'repo')
load_denylist(deny_repo_path, 'repo')

# 1行につき畳んだ形は1回だけ作る(語ごとに作り直さない)。逐語の語は畳んだ側に、
# `re:` の pattern は生の行に当てる。
def deny_hits(line):
    folded = None
    for scope, tlen, needs_fold, hit in deny_terms:
        if needs_fold:
            if folded is None:
                folded = _deny_fold(line)
            if hit(folded):
                yield scope, tlen
        elif hit(line):
            yield scope, tlen

if bad_patterns:
    print('GATE: error (denylist の pattern が不正 ── 張ったつもりの網が無効になる)')
    for b in bad_patterns:
        print('  ' + b)
    sys.exit(2)

if bad_exempt:
    print('GATE: error (.leak-denyexempt の項目が不正 ── 検出器を無効化しかねない)')
    for b in bad_exempt:
        print('  ' + b)
    sys.exit(2)

# --- allowhome(repo スコープ) ------------------------------------------------
# 「ホーム根 + 名前1つ」だけを受ける。根だけ(/home)や配下(/home/agent/.ssh)は形が違う
# ので弾かれる ── 根だけを許すと検出器が丸ごと死に、配下を許すと同じ名前の別の行が
# 素通りする。HOME の match は根+名前ちょうどで止まるので、比較は等値でよい。
ALLOW_HOME_SHAPE = re.compile(r'^(?:/Users/|/home/|[A-Za-z]:\\Users\\)[A-Za-z0-9._-]{2,}$')


def load_allowhome(path):
    """Return ({home: 0}, [(entry, why), ...]) from <repo root>/.leak-allowhome."""
    homes, bad = {}, []
    if not path or not os.path.exists(path):
        return homes, bad
    own = os.path.expanduser('~').rstrip('/\\')
    with open(path, encoding='utf-8', errors='replace') as fh:
        for raw in fh:
            entry = raw.split('#', 1)[0].strip().rstrip('/\\')
            if not entry:
                continue
            if not ALLOW_HOME_SHAPE.match(entry):
                bad.append((entry, 'ホーム根 + 名前1つ の形でない'))
            elif entry.lower() == own.lower():
                # 自分の家だけは許可できない。これを許すと、この機械の本物のホームパスが
                # 宣言ひとつで全部素通りする ── allowhome の存在意義がそこで消える。
                bad.append((entry, '走査しているこの機械自身のホーム'))
            else:
                homes[entry] = 0
    return homes, bad


allow_homes, bad_allow = load_allowhome(allow_repo_path)
if bad_allow:
    print('GATE: error (.leak-allowhome の項目が不正 ── 検出器を無効化しかねない)')
    for entry, why in bad_allow:
        print(f'  {entry}  ── {why}')
    sys.exit(2)

EMAIL = re.compile(r'[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}')
EMAIL_OK = ('users.noreply.github.com', 'example.com', 'example.org', 'example.net', '.invalid', 'localhost')
# SSH remote URL shape (git@host:path) is not a mail address. Classified per match, not by
# adding the host to EMAIL_OK: a host allowlist goes silently narrow by every host nobody
# thought of, and it would also excuse a genuine address at an excluded host (same move as
# HOMEPATH's post-match path-shape classifier, not a lookbehind or a name list). Both
# conditions are required: the local part must be exactly 'git' AND the character right
# after the matched domain must be ':' -- 'git@example.org' with no colon and
# 'someone@host:' with a non-git local part must both still fire.
def _email_is_ssh_remote(line, m):
    local = m.group(0).split('@', 1)[0]
    return local == 'git' and m.end() < len(line) and line[m.end()] == ':'
# HOMEPATH rootedness: match unanchored, then classify the path SHAPE (post-match,
# pre-report). Lead: santhreal/keyhog encodes path-ness as a prefix-class /
# post-match classifier rather than a single-character lookbehind, because a
# one-char lookbehind cannot separate -I/home/<n> (must fire) from
# $case_dir/home/config (must stay clean) -- both have a word char immediately
# before the slash (I vs r). Two earlier rounds proved that conflict.
# Polarity is inverted from keyhog (they reject path-shaped secrets; we fire on
# rooted homes), but the move is the same: stop inspecting the single character
# before the match and classify the whole left shape instead.
#
# Classes the classifier knows:
#   FIRE  - line start; introducer (ws/quote/=/:/(/[/{/</>/|/&/,/;); flag glued
#           (-I/home, -isystem/home, gcc "-I/home") at a token boundary that is
#           NOT a diff marker position; +|- glued to the root unless it is the
#           tail of a word (foo-/home), so indented and quoted diffs fire;
#           redirects < /home and > /home; Windows drive at a token boundary,
#           including the \\?\ and \\.\ extended-length prefixes (strict
#           absolute, keyhog is_windows_absolute spirit).
#   CLEAN - mid-path word (foo/home, case_dir/home); ./ ../ ~ $ % \ ) ] };
#           glob * / **; bare-word commands (cd/home -- same shape as foo/home;
#           the bare-word/command conflict is proven, not a knob); '-word' whose
#           dash sits in diff marker position (foo/home/bar with a diff '-' in
#           front, at any indent or quote depth).
# One definition of "marker position" (_home_marker_position) serves both the
# bare-marker branch and the flag-glue branch, so a diff '-' and its '+' twin
# can never classify differently: the asymmetry is structural, not a rule to
# restate per context.
# Unknown punctuation fails closed (FIRE). A leak gate takes the loud false
# positive over the silent false negative: the '>' class fires on both the doc
# placeholder tail (<world> glued to /home/<n>) and a real path inside markup
# (<li>/home/<n>), because nothing local separates them. The FP side is counted
# in SKILL.md 誤爆.
# 名前の切り出しは、path の境界になり得る文字では必ず止める。止めないと名前がその1文字を
# 飲み、`_home_name_ok` の charset から外れて行ごと clean と読まれる ── 最悪の形は
# `/etc/passwd` の行そのもの(`<名>:x:1000:1000::/home/<名>:/bin/bash` の captured name が
# `<名>:` になる)。閉じ tag(`<code>/home/<名></code>`)と読点(`/home/<名>, then`)も同じ。
# これは path shape の話ではなく capture の話なので、mid-path の `foo/home/bar` を撃つ側へ
# 倒す必要は無い ── 根付きかどうかは `_home_is_rooted` が別に決めており、ここを直しても
# あちらの判定は動かない。停止集合は introducer(= path を導き得る文字)と閉じ括弧の合併:
# 境界として読む文字が名前の中に立てるのは矛盾している。placeholder は今までどおり落ちる
# (`/home/<名>` は `<` で止まって捕獲が空になり、空の名前は `_home_name_ok` が撃たない)。
_HOME_NAME_STOP = ''.join(sorted(set(' \t\n\r"\'`=;|&<>,([{:' + '/)]}')))
_HOME_NAME_CLASS = '[^' + re.escape(_HOME_NAME_STOP) + ']+'
HOME = re.compile(
    r'/Users/(' + _HOME_NAME_CLASS + r')'
    r'|/home/(' + _HOME_NAME_CLASS + r')'
    r'|([A-Za-z]):\\Users\\([^\\\s"\'`]+)')
HOME_OK = {'victim', 'you', 'user', 'username', 'USERNAME', 'me', 'name', 'someone', 'alice', 'bob'}
# Path introducers: the slash after these is a path root. ')' '}' ']' stay out --
# they continue a path / close an expansion ($(pwd)/home stays clean). '<' and
# '>' are both in, so cat </home/n and echo >/home/n fire.
_HOME_INTRODUCER = set(' \t\n\r"\'`=;|&<>,([{:')

def _home_marker_position(line, i):
    """True when line[i] sits exactly where a diff marker sits.

    Only indent, or a quote / '>' quote that is itself in marker position, may
    stand behind it -- a quote anywhere mid-line is an ordinary token boundary,
    not a diff context. This is the single definition of the position, so a '-'
    and a '+' in the same spot are always classified alike.
    """
    while True:
        k = i - 1
        while k >= 0 and line[k] in ' \t':
            k -= 1
        if k < 0:
            return True
        if line[k] not in '>"\'`':
            return False
        i = k

def _home_flag_glued(line, start):
    """Option flag glued to the path: -I/home, -isystem/home, CFLAGS+=-I/home.

    The leading '-' must sit at a token boundary that is not a diff marker
    position, so word-I/home stays mid-path (honest residual of
    flag-not-at-token-start; not recoverable without the refuted token rule's
    false positives). A '-' in marker position is a diff marker, not a flag:
    '-' in front of foo/home/bar is a diff-removed relative path and is
    indistinguishable from '-I/home/<n>' locally, so it classifies exactly like
    the '+' twin of the same line at every indent and quote depth. A quote that
    is not itself in marker position is an ordinary token boundary, so
    gcc "-I/home/<n>" and CC="-I/home/<n>" stay flags and fire.
    """
    j = start - 1
    if j < 0 or not (line[j].isalnum() or line[j] in '._'):
        return False
    k = j
    while k >= 0 and (line[k].isalnum() or line[k] in '._'):
        k -= 1
    if k < 0 or line[k] != '-':
        return False
    flag_start = k - 1 if k >= 1 and line[k - 1] == '-' else k
    if _home_marker_position(line, flag_start):
        return False
    prev = line[flag_start - 1]
    if prev == '+':
        return not _home_marker_position(line, flag_start - 1)
    return prev in _HOME_INTRODUCER

def _home_is_rooted(line, start, kind):
    """Post-match path-shape classifier. kind: 'posix' | 'windows'."""
    if kind == 'windows':
        # Strict absolute: drive letter itself must be at a token boundary.
        # Prevents reading the last letter of a word as a drive (unanchored gap).
        if start == 0:
            return True
        prev = line[start - 1]
        if prev == '\\':
            # Extended-length / device namespace prefix (\\?\C:\, \\.\C:\): only
            # separators and the namespace selector may stand between the token
            # boundary and the drive letter, so the drive is still rooted.
            k = start - 1
            while k >= 0 and line[k] in '\\?.':
                k -= 1
            return k < 0 or line[k] in _HOME_INTRODUCER
        if prev.isalnum() or prev in '._$%~/':
            return False
        return True
    if start == 0:
        return True
    j = start - 1
    ch = line[j]
    if _home_flag_glued(line, start):
        return True
    if ch in '+-*':
        if ch == '*':
            return False  # glob */ **
        # A marker glued straight to the root is a prefix (diff marker, bullet,
        # flag, redirect target), and the path behind it is still rooted. Only a
        # word character IMMEDIATELY behind makes it the tail of a component:
        # foo-/home is mid-token, foo -/home is a free-standing marker.
        if j == 0:
            return True
        prev = line[j - 1]
        return not (prev.isalnum() or prev in '._')
    # Mid-path / relative / expansion / env (includes bare ) ] } so $(pwd)/home
    # and ${TMPDIR}/home stay clean without treating closers as boundaries).
    if ch.isalnum() or ch in '._~$%\\)]}':
        return False
    return True  # introducer, or unknown punctuation failing closed

def _home_name_ok(name):
    return bool(
        name
        and re.match(r'^[A-Za-z0-9._-]{2,}$', name)
        and name not in HOME_OK
        and not name.startswith('.')
    )

def home_hits(line):
    """Yield (match, name) for each rooted absolute home path in line."""
    for m in HOME.finditer(line):
        if m.group(3) is not None:
            name = m.group(4)
            kind = 'windows'
        else:
            name = m.group(1) or m.group(2)
            kind = 'posix'
        if not _home_name_ok(name):
            continue
        if _home_is_rooted(line, m.start(), kind):
            # allowhome は rootedness の後で見る。前で見ると、そもそも fire しない
            # 出現まで抑制数に数えてしまい、stale 判定が効かなくなる。
            if m.group(0) in allow_homes:
                allow_homes[m.group(0)] += 1
                continue
            yield m, name
# 明らかに秘密でない placeholder 値(example/dummy/POC 等)は SECRET から除外し FP を抑える
PLACEHOLDER_VAL = re.compile(r'(?i)(example|dummy|placeholder|changeme|redacted|sample|do-not-leak|POC|<[a-z_]|\{\{|xxxx|your[-_])')
SUPPRESS = 'leak-ok'   # この文字列を含む行は全カテゴリで除外(既知 FP の明示的抑制)
SECRET = [
    # `\b` が要る: hyphen を許した瞬間 `risk-management-...` の `sk-` が当たる。
    ('sk- key', re.compile(r'\bsk-[A-Za-z0-9][A-Za-z0-9_-]{15,}')),
    ('gh token', re.compile(r'gh[pousr]_[A-Za-z0-9]{20,}')),
    # fine-grained PAT は gh[pousr]_ の形ではない(`github_pat_`)ので別項が要る。
    ('gh fine-grained PAT', re.compile(r'\bgithub_pat_[A-Za-z0-9_]{20,}')),
    ('AWS key', re.compile(r'AKIA[0-9A-Z]{16}')),
    ('PEM 秘密鍵', re.compile(r'-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY-----')),
    ('secret 代入', re.compile(r'(?i)\b(?:api[_-]?key|secret|token|password|passwd|authorization|bearer)\b\s*[:=]\s*["\'][^"\']{12,}["\']')),
    # 引用符なしの値(.env 形)。値側は空白と行内コメント記号で切る。PLACEHOLDER_VAL が
    # `<your-token>` `changeme` 等を落とすのは引用符つきと同じ経路。
    ('secret 代入(引用符なし)', re.compile(r'(?i)\b(?:api[_-]?key|secret|token|password|passwd|authorization|bearer)\b\s*[:=]\s*[A-Za-z0-9_+-]{12,}(?![A-Za-z0-9_+.(\[-])')),
]
# 名前で中身を読まないと決める側。csv/tsv はここから外した ── 実質テキストなので、
# 中の secret/email/home path/denylist 語が名前 warn だけで素通りしていた(2026-07-30)。
DATA_EXT = re.compile(r'\.(xlsx|xls|pdf|docx|doc|pptx|ppt|zip|db|sqlite3?)$', re.I)
# 実質テキストのデータファイル。DATAFILE として名指しは続ける(実/顧客データかは人が見る)が、
# 中身も検出器に通し、未走査には数えない。
DATA_EXT_TEXT = re.compile(r'\.(csv|tsv)$', re.I)
TEXT_EXT = re.compile(r'\.(md|py|ts|js|tsx|jsx|sh|json|yml|yaml|txt|html|css|toml|cfg|ini|env|example)$', re.I)

hits = {'SECRET': [], 'EMAIL': [], 'HOMEPATH': [], 'DENY': [], 'DATAFILE': []}
stale = []
QUOTED_SUPPRESS = re.compile(r"['\"`]" + SUPPRESS + r"['\"`]")

def matches_any(line):
    for _, rx in SECRET:
        m = rx.search(line)
        if m and not PLACEHOLDER_VAL.search(m.group(0)):
            return True
    for m in EMAIL.finditer(line):
        if _email_is_ssh_remote(line, m):
            continue
        e = m.group(0)
        if not any(ok in e for ok in EMAIL_OK) and 'noreply' not in e:
            return True
    for _m, _name in home_hits(line):
        return True
    return any(True for _ in deny_hits(line))

# 走査集合の計器。列挙された数と実際に本文を読んだ数が「どこで」乖離したかを理由別に持つ。
# 「検出器が 0 件」と「検査対象が 0 件」は出力上まったく同じ pass に見える ── その差を出すのがこれ。
# 不変条件: このループのどの continue も、必ずどれかのカウンタを上げてから抜ける(暗黙の skip を作らない)。
n_enumerated = len(records)
n_scanned = 0       # 本文を実際に読んで照合した
n_from_object = 0   # そのうち blob(commit/push される中身)から読んだ
n_from_wt = 0       # そのうち作業ツリーから読んだ
n_wt_absent = 0     # disk に無く object から読んだ(sparse checkout・削除済み)
n_obj_fallback = 0  # blob が読めず作業ツリーで代替した
n_datafile = 0      # 拡張子で binary データと判定(中身は読まず DATAFILE で報告)
n_binary = 0        # 未知拡張子で NUL 混じり = binary としてスキップ
n_submodule = 0     # gitlink ── 親 repo から中身が見えない
n_unread = 0        # 中身を1バイトも取れなかった
n_suppressed = 0    # `leak-ok` で全検出器を通さなかった行
# 「対象を見ていない record」の実数。理由別カウンタは1 record で2つ立ちうる(blob を読めず
# 作業ツリーへ落ちた binary 等)ので、合算ではなくループ内で record ごとに1だけ上げる。
# 計器の総数が列挙数を超えたら、その時点で数え方のほうが壊れている。
n_unscanned = 0
unread_paths = []   # 未走査 path は名指しで出す(件数だけだとどれか分からない)
submodule_paths = []
wt_fallback_paths = []
obj_fallback_paths = []

for f, fmode, oid in records:
    if fmode == '160000':
        # gitlink。親からは中身が見えないので、走査したふりをせず名指しで未走査に計上する。
        n_submodule += 1
        n_unscanned += 1
        submodule_paths.append(f)
        continue
    # binary データファイルは中身を読まず名前で拾う
    if DATA_EXT.search(f):
        hits['DATAFILE'].append(f)
        n_datafile += 1
        n_unscanned += 1
        continue
    # csv/tsv は名指ししたうえで中身も読む。名前 warn だけで通すと、実質テキストの中の
    # secret/email/home path/denylist 語が検出器に一度も当たらない。
    if DATA_EXT_TEXT.search(f):
        hits['DATAFILE'].append(f)
    # 未知拡張子は先頭だけ嗅いで判定する(NUL 混じりは binary 扱いでスキップ・本文は読まない)
    sniff = not TEXT_EXT.search(f)
    data, origin, note = get_content(f, oid, src_pref, sniff)
    if data is None:
        n_unread += 1
        n_unscanned += 1
        unread_paths.append(f'{f}  ({note})')
        continue
    off_subject = note == 'object-fallback'
    if note and note.startswith('worktree-fallback:'):
        n_wt_absent += 1
        wt_fallback_paths.append(f'{f}  ({note.split(":", 1)[1]})')
    elif off_subject:
        n_obj_fallback += 1
        obj_fallback_paths.append(f)
    if data is BINARY:
        n_binary += 1
        n_unscanned += 1
        continue
    if off_subject:
        n_unscanned += 1
    lines = data.decode('utf-8', errors='replace').splitlines()
    n_scanned += 1
    if origin == 'object':
        n_from_object += 1
    else:
        n_from_wt += 1
    for i, line in enumerate(lines, 1):
        if SUPPRESS in line:
            n_suppressed += 1
            # stale 監査: 抑制が何も抑制していない行は候補として報告(引用符/backtick 内の言及は対象外)
            if not QUOTED_SUPPRESS.search(line) and not matches_any(line):
                stale.append(f'{f}:{i}')
            continue
        # 出力は fingerprint のみ(生の値を印字しない ── 出力自体が transcript へ落ちて再漏洩するため)
        for label, rx in SECRET:
            m = rx.search(line)
            if m and not PLACEHOLDER_VAL.search(m.group(0)):
                g = m.group(0)
                hits['SECRET'].append(f'{f}:{i}  [{label}]  len={len(g)} head={g[:4]}...')
        for m in EMAIL.finditer(line):
            if _email_is_ssh_remote(line, m):
                continue
            e = m.group(0)
            if not any(ok in e for ok in EMAIL_OK) and 'noreply' not in e:
                local, _, dom = e.partition('@')
                hits['EMAIL'].append(f'{f}:{i}  {local[:2]}***@{dom}')
        for m, name in home_hits(line):
            # fingerprint only: real username is masked
            hits['HOMEPATH'].append(f'{f}:{i}  {m.group(0).replace(name, name[:1] + "***")}')
        for scope, tlen in deny_hits(line):
            hits['DENY'].append(f'{f}:{i}  <denylist/{scope}: ***({tlen})>')

blobs.close()

hard = sum(len(hits[k]) for k in ('SECRET', 'EMAIL', 'HOMEPATH', 'DENY'))
warn = len(hits['DATAFILE'])

def dump(k, title, cap=25):
    if hits[k]:
        print(f'\n[{k}] {title}  ({len(hits[k])})')
        for h in hits[k][:cap]:
            print('  ' + h)
        if len(hits[k]) > cap:
            print(f'  … 他 {len(hits[k]) - cap} 件')

dump('SECRET', 'API key/token/秘密鍵 ── commit 厳禁')
dump('EMAIL', '個人 email ── placeholder/noreply へ')
dump('HOMEPATH', '絶対ホームパス ── ~ / $HOME へ相対化')
dump('DENY', 'denylist 語(実名/勤務先/顧客名)── redact か除外')
dump('DATAFILE', 'binary データ ── 実/顧客データでないか確認(問題なら .gitignore へ)')

if allow_homes:
    used = {e: n for e, n in allow_homes.items() if n}
    unused = sorted(e for e, n in allow_homes.items() if not n)
    if used:
        print(f'\n[ALLOWHOME] .leak-allowhome が抑制した HOMEPATH  ({sum(used.values())})')
        for e in sorted(used):
            print(f'  {e}  {used[e]} 件')
    if unused:
        print(f'\n[STALE-ALLOWHOME] 何も抑制していない宣言(候補・情報のみ・fail にしない)  ({len(unused)})')
        for e in unused:
            print('  ' + e)

if stale:
    print(f'\n[STALE-SUPPRESSION] `leak-ok` が何も抑制していない行(候補・情報のみ・fail にしない)  ({len(stale)})')
    for h in stale[:25]:
        print('  ' + h)
    if len(stale) > 25:
        print(f'  … 他 {len(stale) - 25} 件')

print()
# 走査集合の可視化 ── hit 0 件の pass が「検査して clean」なのか「そもそも検査していない」なのかは
# 件数を出さない限り区別できない。未走査は理由別に必ず内訳へ出し、path も名指しする。
# n_unscanned はループ内で record ごとに1だけ上がっている(理由別カウンタの合算ではない)。
# object-fallback(公開される blob を読めず作業ツリーで代替した)もそこに入る ──
# 別の中身を読んだ走行は「対象を見た」ことにならないので、未走査と同じく pass を warn に落とす。
origin = []
if n_from_object:
    origin.append(f'object {n_from_object}')
if n_from_wt:
    origin.append(f'作業ツリー {n_from_wt}')
origin_s = f'(読んだ中身: {", ".join(origin)})' if origin else ''
print(f'[SCAN-SET] 列挙 {n_enumerated} 件 / 本文走査 {n_scanned} {origin_s}'.rstrip())

reasons = []
if n_datafile:
    reasons.append(f'binary データ {n_datafile}(名前で判定・DATAFILE で報告)')
if n_binary:
    reasons.append(f'binary skip {n_binary}(NUL 混じり)')
if n_submodule:
    reasons.append(f'submodule {n_submodule}(親からは中身が見えない)')
if n_unread:
    reasons.append(f'内容取得不能 {n_unread}')
if n_obj_fallback:
    reasons.append(f'対象ずれ {n_obj_fallback}(blob を読めず作業ツリーで代替)')
if reasons:
    print(f'  未走査/対象ずれ {n_unscanned} 件(record 実数)── 理由別: ' + ' / '.join(reasons))
    print('  この件数が黙って増えるのが「検査せずに pass」── pass を clean と読む前にここを見る')
for p in submodule_paths[:10]:
    print(f'  [UNSCANNED submodule] {p}')
if len(submodule_paths) > 10:
    print(f'  … 他 {len(submodule_paths) - 10} 件')
for p in unread_paths[:10]:
    print(f'  [UNSCANNED] {p}')
if len(unread_paths) > 10:
    print(f'  … 他 {len(unread_paths) - 10} 件')
if n_wt_absent:
    # 以前はここが黙って skip だった(sparse checkout・削除済み・権限なしで丸ごと未走査)
    print(f'  作業ツリーから読めず object から読んだ: {n_wt_absent} 件')
    for p in wt_fallback_paths[:10]:
        print(f'    {p}')
    if len(wt_fallback_paths) > 10:
        print(f'    … 他 {len(wt_fallback_paths) - 10} 件')
if n_obj_fallback:
    print(f'  blob を読めず作業ツリーで代替した: {n_obj_fallback} 件(公開される中身とは限らない)')
    for p in obj_fallback_paths[:10]:
        print(f'    [SUBJECT-MISMATCH] {p}')
    if len(obj_fallback_paths) > 10:
        print(f'    … 他 {len(obj_fallback_paths) - 10} 件')
if n_suppressed:
    print(f'  `leak-ok` で全検出器を通さなかった行: {n_suppressed}')

# DENY は denylist が空だと「検査して 0 件」ではなく「検出器が動いていない」。
# 差が出力に見えないと、不活性な gate の pass を clean と読み違える。
if deny_terms:
    scopes = sorted({s for s, _, _, _ in deny_terms})
    print(f'[DENY-INSTRUMENT] 検出器 active ── 語 {len(deny_terms)} 件 (scope: {", ".join(scopes)})')
else:
    print('[DENY-INSTRUMENT] 検出器 inactive ── denylist に有効語なし(実名/顧客名は未検査。0 件は clean の意味ではない)')
    print('  repo 単位で張る: $(git rev-parse --git-common-dir)/leak-denylist (`re:` で pattern も可)')

# linked worktree で common dir 側に宣言が無い時だけ出す。ここは「宣言が無い」と
# 「本体 worktree の旧位置にある宣言が届いていない」を局所には区別できない位置で、
# 前者は大多数の repo の正常な状態なので error にはしない(fail closed にすると
# repo denylist を持たない全 repo の linked worktree が毎回止まり、--no-verify を教える)。
# 区別できないこと自体を面に出すのがここの役目。
if linked_worktree and not deny_common_path and not exempt_common_path:
    print('[DENY-SCOPE] linked worktree ── repo スコープの宣言が git common dir に無い')
    print('  本体 worktree の <repo root>/.leak-* はここからは読めない。宣言があるなら')
    print('  $(git rev-parse --git-common-dir)/leak-denylist へ移すと全 worktree で効く')

# 抑制は必ず数で見せる ── 黙って外れた語があると、pass が何を検査した pass なのか読めない。
if exempt_terms:
    hit = {t: n for t, n in exempt_terms.items() if n}
    stale = [t for t, n in exempt_terms.items() if not n]
    if hit:
        print(f'[DENY-EXEMPT] この repo が global から外した語  ({len(hit)})')
        for t in hit:
            print(f'  ***({len(t)})  <.leak-denyexempt>')
    if stale:
        print(f'[STALE-DENYEXEMPT] global に無い宣言(候補・情報のみ・fail にしない)  ({len(stale)})')
        for t in stale:
            print(f'  ***({len(t)})  global denylist に該当語なし ── 語が変わったか、宣言が要らなくなった')
if hard:
    print(f'GATE: fail (巻き込み危険 {hard} 件 ── 上を redact / placeholder / .gitignore で処置してから commit)')
    if hits['DATAFILE']:
        print('  ※ DATAFILE(warn)も併せて確認')
    print('  .gitignore 追記案(実データ/秘密はローカル退避先を gitignore):')
    for f in hits['DATAFILE'][:10]:
        print(f'    {f}')
    sys.exit(1)
# 列挙はあるのに1件も読めず、かつ理由が方針上のスキップ(binary/submodule)でない ── 全盲の走行。
# 元の quotePath 欠陥はまさにこの形(全 path が disk に無い)で GATE: pass を出していた。
if n_scanned == 0 and n_unread > 0:
    print(f'GATE: error (列挙 {n_enumerated} 件のうち1件も中身を読めていない ── 検査できていない = 安全ではない)')
    print('  上の [UNSCANNED] を見る。列挙側(git の path 出力)か読み取り側の故障で、0 件 hit は clean の意味ではない')
    sys.exit(2)
if warn or n_unscanned:
    bits = []
    if warn:
        bits.append(f'binary データ {warn} 件')
    if n_unscanned - n_datafile > 0:
        bits.append(f'未走査/対象ずれ {n_unscanned - n_datafile} 件')
    print(f'GATE: warn ({" / ".join(bits)} ── 実/顧客データでなく、未走査が想定どおりなら通してよい)')
    sys.exit(0)
print(f'GATE: pass (PII/secret/実データの巻き込みなし ── {n_scanned} 件を全数走査)')
sys.exit(0)
PY
exit $?
